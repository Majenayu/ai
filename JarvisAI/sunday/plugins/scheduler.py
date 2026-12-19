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
    ):
        self.storage_path = Path(storage_path)
        self.execute = execute
        self.clock = clock
        self.logger = logger or logging.getLogger("sunday.scheduler")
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

    def _run(self) -> None:
        while not self._stopping.is_set():
            due = []
            with self._lock:
                now = self.clock()
                for key, job in list(self.jobs.items()):
                    if job["run_at"] <= now:
                        due.append(job)
                        del self.jobs[key]
                if due:
                    self._save()
                next_time = min(
                    (job["run_at"] for job in self.jobs.values()),
                    default=None,
                )
            for job in due:
                try:
                    self.execute(
                        job["plugin_id"], job["tool_name"], job["arguments"]
                    )
                except Exception:
                    self.logger.exception(
                        "Scheduled plugin job %s failed.", job["id"]
                    )
            timeout = 60.0 if next_time is None else max(
                0.01, min(60.0, next_time - self.clock())
            )
            self._wake.wait(timeout)
            self._wake.clear()


def new_job_id() -> str:
    return uuid.uuid4().hex
