"""Persistent, cancellable background job scheduler for plugin tools."""

import json
import logging
import os
from pathlib import Path
import threading
import time
from typing import Callable
import uuid


class JobScheduler:
    """Persist scheduled tool calls and execute them on one worker thread."""

    def __init__(
        self,
        storage_path: str | Path,
        execute: Callable[[str, str, dict], object],
        *,
        start_worker: bool = True,
        clock: Callable[[], float] = time.time,
        logger: logging.Logger | None = None,
        max_attempts: int = 3,
        backoff_seconds: float = 60.0,
        missed_grace_seconds: float = 3600.0,
        notify_missed: Callable[[dict], None] | None = None,
    ):
        self.storage_path = Path(storage_path)
        self.execute = execute
        self.clock = clock
        self.logger = logger or logging.getLogger("sunday.scheduler")
        self.max_attempts = max(1, int(max_attempts))
        self.backoff_seconds = max(0.0, float(backoff_seconds))
        self.missed_grace_seconds = max(0.0, float(missed_grace_seconds))
        self.notify_missed = notify_missed
        self._lock = threading.RLock()
        self._wake = threading.Event()
        self._stopping = threading.Event()
        self.jobs = self._load()
        self._worker = None
        if start_worker:
            self.start()

    def start(self) -> None:
        if self._worker is None and not self._stopping.is_set():
            self._worker = threading.Thread(
                target=self._run, name="SundayJobScheduler", daemon=True
            )
            self._worker.start()

    def _load(self) -> dict[str, dict]:
        try:
            value = json.loads(self.storage_path.read_text(encoding="utf-8"))
        except FileNotFoundError:
            return {}
        except (OSError, json.JSONDecodeError) as error:
            self.logger.error("Could not load persisted scheduler jobs: %s", error)
            return {}
        if not isinstance(value, dict):
            self.logger.error("Persisted scheduler data is not an object.")
            return {}
        return {
            key: job
            for key, job in value.items()
            if isinstance(key, str)
            and isinstance(job, dict)
            and isinstance(job.get("run_at"), (int, float))
        }

    def _save(self) -> None:
        self.storage_path.parent.mkdir(parents=True, exist_ok=True)
        temporary = self.storage_path.with_suffix(self.storage_path.suffix + ".tmp")
        temporary.write_text(json.dumps(self.jobs, indent=2), encoding="utf-8")
        os.replace(temporary, self.storage_path)

    def schedule(
        self,
        plugin_id: str,
        job_id: str,
        run_at: float,
        tool_name: str,
        arguments: dict,
    ) -> str:
        if not plugin_id or not job_id or not tool_name:
            raise ValueError("Scheduled jobs need plugin, job, and tool IDs.")
        if not isinstance(arguments, dict):
            raise TypeError("Scheduled job arguments must be a JSON object.")
        key = f"{plugin_id}:{job_id}"
        job = {
            "id": key,
            "plugin_id": plugin_id,
            "run_at": float(run_at),
            "tool_name": tool_name,
            "arguments": arguments,
            "attempts": 0,
            "status": "pending",
            "last_error": "",
        }
        json.dumps(job)
        with self._lock:
            self.jobs[key] = job
            self._save()
        self._wake.set()
        return key

    def cancel(self, plugin_id: str, job_id: str) -> bool:
        key = f"{plugin_id}:{job_id}"
        with self._lock:
            if key not in self.jobs:
                return False
            del self.jobs[key]
            self._save()
        self._wake.set()
        return True

    def list_jobs(self, plugin_id: str | None = None) -> list[dict]:
        with self._lock:
            jobs = list(self.jobs.values())
        if plugin_id is not None:
            jobs = [job for job in jobs if job["plugin_id"] == plugin_id]
        return sorted(jobs, key=lambda job: job["run_at"])

    def stop(self, timeout: float = 1.0) -> None:
        self._stopping.set()
        self._wake.set()
        if self._worker is not None:
            self._worker.join(timeout)

    def run_due(self, now: float | None = None) -> dict:
        """Run due jobs once. Jobs are removed only after success.

        On failure the job is kept with an incremented attempt count and an
        exponential backoff, up to max_attempts, then marked failed.
        Jobs overdue by more than missed_grace_seconds are not run; they are
        marked missed and notify_missed is called once.
        Returns counts: ran, succeeded, retried, failed, missed.
        """
        now = self.clock() if now is None else now
        counts = {"ran": 0, "succeeded": 0, "retried": 0, "failed": 0, "missed": 0}
        with self._lock:
            due = [
                job for job in self.jobs.values()
                if job.get("status", "pending") == "pending" and job["run_at"] <= now
            ]
        for job in sorted(due, key=lambda j: j["run_at"]):
            key = job["id"]
            # Cancel-during-run / reschedule check: only run if still pending.
            with self._lock:
                current = self.jobs.get(key)
                if current is None or current.get("status", "pending") != "pending":
                    continue
                if now - current["run_at"] > self.missed_grace_seconds and current.get("attempts", 0) == 0:
                    current["status"] = "missed"
                    self._save()
                    missed_job = dict(current)
                else:
                    missed_job = None
            if missed_job is not None:
                counts["missed"] += 1
                self.logger.warning("Scheduled job %s missed (overdue).", key)
                if self.notify_missed is not None:
                    try:
                        self.notify_missed(missed_job)
                    except Exception:
                        self.logger.exception("Missed-job notification failed for %s.", key)
                continue
            counts["ran"] += 1
            try:
                result = self.execute(job["plugin_id"], job["tool_name"], job["arguments"])
                ok = getattr(result, "ok", True)
                if ok is False:
                    raise RuntimeError(getattr(result, "speech", "tool reported failure"))
            except Exception as error:
                with self._lock:
                    current = self.jobs.get(key)
                    if current is None:
                        continue
                    current["attempts"] = int(current.get("attempts", 0)) + 1
                    current["last_error"] = str(error)[:500]
                    if current["attempts"] >= self.max_attempts:
                        current["status"] = "failed"
                        counts["failed"] += 1
                        self.logger.error(
                            "Scheduled job %s failed permanently after %s attempts: %s",
                            key, current["attempts"], error,
                        )
                    else:
                        current["run_at"] = now + self.backoff_seconds * (2 ** (current["attempts"] - 1))
                        counts["retried"] += 1
                        self.logger.warning(
                            "Scheduled job %s failed (attempt %s), retrying at %s: %s",
                            key, current["attempts"], current["run_at"], error,
                        )
                    self._save()
            else:
                with self._lock:
                    # Remove only after success, and only if not rescheduled meanwhile.
                    current = self.jobs.get(key)
                    if current is not None and current.get("run_at") == job["run_at"]:
                        del self.jobs[key]
                        self._save()
                counts["succeeded"] += 1
        return counts

    def _run(self) -> None:
        while not self._stopping.is_set():
            self.run_due()
            with self._lock:
                pending = [
                    job["run_at"] for job in self.jobs.values()
                    if job.get("status", "pending") == "pending"
                ]
                next_time = min(pending, default=None)
            timeout = 60.0 if next_time is None else max(
                0.01, min(60.0, next_time - self.clock())
            )
            self._wake.wait(timeout)
            self._wake.clear()

def new_job_id() -> str:
    return uuid.uuid4().hex
