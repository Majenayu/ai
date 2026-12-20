"""SQLite task store: tasks, plan steps, attempts, results, approvals, events.

The executor checkpoints after every state change, so a crash or restart
can resume or report cleanly. Connections are short-lived, so the store is
safe to use from the engine thread and the HUD thread.
"""

from __future__ import annotations

from contextlib import contextmanager
import json
from pathlib import Path
import sqlite3
import threading
import time
from typing import Any, Iterator
import uuid

from . import states
from .plan import Limits, Plan, PlanStep

SCHEMA = """
CREATE TABLE IF NOT EXISTS tasks (
    id TEXT PRIMARY KEY, goal TEXT NOT NULL, state TEXT NOT NULL,
    agent_id TEXT NOT NULL DEFAULT 'sunday', limits_json TEXT NOT NULL,
    reason TEXT NOT NULL DEFAULT '', tool_calls INTEGER NOT NULL DEFAULT 0,
    replans INTEGER NOT NULL DEFAULT 0, questions_json TEXT NOT NULL DEFAULT '[]',
    created_at REAL NOT NULL, updated_at REAL NOT NULL,
    started_at REAL, finished_at REAL
);
CREATE TABLE IF NOT EXISTS steps (
    task_id TEXT NOT NULL, seq INTEGER NOT NULL, step_id TEXT NOT NULL,
    tool TEXT NOT NULL, arguments_json TEXT NOT NULL,
    depends_on_json TEXT NOT NULL DEFAULT '[]', expected TEXT NOT NULL DEFAULT '',
    why TEXT NOT NULL DEFAULT '', state TEXT NOT NULL,
    attempts INTEGER NOT NULL DEFAULT 0, risk TEXT NOT NULL DEFAULT 'safe',
    reason TEXT NOT NULL DEFAULT '', tainted INTEGER NOT NULL DEFAULT 0,
    PRIMARY KEY (task_id, seq)
);
CREATE TABLE IF NOT EXISTS attempts (
    task_id TEXT NOT NULL, seq INTEGER NOT NULL, attempt INTEGER NOT NULL,
    started_at REAL NOT NULL, finished_at REAL, outcome TEXT,
    error_code TEXT, error TEXT, PRIMARY KEY (task_id, seq, attempt)
);
CREATE TABLE IF NOT EXISTS results (
    task_id TEXT NOT NULL, step_id TEXT NOT NULL, ok INTEGER NOT NULL,
    speech TEXT NOT NULL, display TEXT NOT NULL, data_json TEXT NOT NULL,
    changed_json TEXT NOT NULL, verified INTEGER, truncated INTEGER NOT NULL DEFAULT 0,
    untrusted INTEGER NOT NULL DEFAULT 0, PRIMARY KEY (task_id, step_id)
);
CREATE TABLE IF NOT EXISTS approvals (
    task_id TEXT NOT NULL, step_id TEXT NOT NULL, approval_id TEXT NOT NULL,
    summary TEXT NOT NULL, provenance TEXT NOT NULL DEFAULT '', outcome TEXT,
    created_at REAL NOT NULL, PRIMARY KEY (task_id, approval_id)
);
CREATE TABLE IF NOT EXISTS events (
    id INTEGER PRIMARY KEY AUTOINCREMENT, task_id TEXT NOT NULL, time REAL NOT NULL,
    kind TEXT NOT NULL, payload_json TEXT NOT NULL
);
"""


class TaskStore:
    def __init__(self, path: str | Path, *, clock=time.time):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.clock = clock
        self._lock = threading.RLock()
        with self._connect() as conn:
            conn.execute("PRAGMA journal_mode=WAL")
            conn.executescript(SCHEMA)

    @contextmanager
    def _connect(self) -> Iterator[sqlite3.Connection]:
        with self._lock:
            conn = sqlite3.connect(self.path, timeout=10)
            conn.row_factory = sqlite3.Row
            # WAL + NORMAL keeps every checkpoint durable across an app crash
            # (only a power loss can drop the last commit) and is much faster.
            conn.execute("PRAGMA synchronous=NORMAL")
            try:
                yield conn
                conn.commit()
            finally:
                conn.close()

    # ---- tasks -----------------------------------------------------------

    def create_task(self, plan: Plan, limits: Limits, *, agent_id: str = "sunday",
                    state: str = states.PLANNED) -> str:
        task_id = uuid.uuid4().hex[:12]
        now = self.clock()
        with self._connect() as conn:
            conn.execute(
                "INSERT INTO tasks (id, goal, state, agent_id, limits_json, questions_json, "
                "created_at, updated_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                (task_id, plan.goal[:500], state, agent_id, json.dumps(limits.__dict__),
                 json.dumps(plan.questions[:5]), now, now),
            )
            self._insert_steps(conn, task_id, plan.steps, start_seq=0)
        self.add_event(task_id, "task_created", {"goal": plan.goal[:200], "steps": len(plan.steps)})
        return task_id

    @staticmethod
    def _insert_steps(conn, task_id: str, steps: list[PlanStep], start_seq: int) -> None:
        for offset, step in enumerate(steps):
            conn.execute(
                "INSERT INTO steps (task_id, seq, step_id, tool, arguments_json, depends_on_json, "
                "expected, why, state) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (task_id, start_seq + offset, step.id, step.tool, json.dumps(step.arguments),
                 json.dumps(step.depends_on), step.expected, step.why, states.STEP_PENDING),
            )

    def get_task(self, task_id: str) -> dict[str, Any] | None:
        with self._connect() as conn:
            row = conn.execute("SELECT * FROM tasks WHERE id = ?", (task_id,)).fetchone()
        if row is None:
            return None
        task = dict(row)
        task["limits"] = Limits.from_dict(json.loads(task.pop("limits_json")))
        task["questions"] = json.loads(task.pop("questions_json"))
        return task

    def set_task_state(self, task_id: str, new_state: str, reason: str = "") -> None:
        with self._connect() as conn:
            row = conn.execute("SELECT state FROM tasks WHERE id = ?", (task_id,)).fetchone()
            if row is None:
                raise KeyError(task_id)
            states.check_task_transition(row["state"], new_state)
            now = self.clock()
            started = now if new_state == states.RUNNING else None
            finished = now if new_state in states.TERMINAL_TASK_STATES else None
            conn.execute(
                "UPDATE tasks SET state = ?, reason = ?, updated_at = ?, "
                "started_at = COALESCE(started_at, ?), finished_at = COALESCE(?, finished_at) "
                "WHERE id = ?",
                (new_state, reason[:500], now, started, finished, task_id),
            )
        self.add_event(task_id, "task_state", {"state": new_state, "reason": reason[:300]})

    def set_questions(self, task_id: str, questions: list[str]) -> None:
        with self._connect() as conn:
            conn.execute("UPDATE tasks SET questions_json = ? WHERE id = ?",
                         (json.dumps([str(q)[:300] for q in questions[:5]]), task_id))

    def increment(self, task_id: str, column: str) -> int:
        if column not in {"tool_calls", "replans"}:
            raise ValueError(column)
        with self._connect() as conn:
            conn.execute(f"UPDATE tasks SET {column} = {column} + 1 WHERE id = ?", (task_id,))
            row = conn.execute(f"SELECT {column} FROM tasks WHERE id = ?", (task_id,)).fetchone()
        return int(row[0])

    def list_tasks(self, *, states_in=None, limit: int = 20) -> list[dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT id, goal, state, reason, updated_at FROM tasks "
                "ORDER BY updated_at DESC, rowid DESC"
            ).fetchall()
        items = [dict(r) for r in rows if states_in is None or r["state"] in states_in]
        return items[:limit]

    def mark_interrupted_on_startup(self) -> list[str]:
        """Active tasks left by a crash become interrupted; running steps become unknown."""
        active = (states.RUNNING, states.AWAITING_APPROVAL, states.REPLANNING, states.PLANNED)
        with self._connect() as conn:
            rows = conn.execute(
                f"SELECT id, state FROM tasks WHERE state IN ({','.join('?' * len(active))})",
                active,
            ).fetchall()
        interrupted = []
        for row in rows:
            for step in self.get_steps(row["id"]):
                if step["state"] == states.STEP_RUNNING:
                    self.set_step_state(row["id"], step["seq"], states.STEP_UNKNOWN,
                                        "Sunday stopped while this step was running.")
                elif step["state"] == states.STEP_AWAITING_APPROVAL:
                    self.set_step_state(row["id"], step["seq"], states.STEP_PENDING,
                                        "The approval was lost when Sunday stopped.")
            if row["state"] == states.PLANNED:
                self.set_task_state(row["id"], states.RUNNING, "recovering")
            self.set_task_state(row["id"], states.INTERRUPTED, "Sunday stopped during this task.")
            interrupted.append(row["id"])
        return interrupted

    # ---- steps -----------------------------------------------------------

    def get_steps(self, task_id: str) -> list[dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT * FROM steps WHERE task_id = ? ORDER BY seq", (task_id,)
            ).fetchall()
        steps = []
        for row in rows:
            item = dict(row)
            item["arguments"] = json.loads(item.pop("arguments_json"))
            item["depends_on"] = json.loads(item.pop("depends_on_json"))
            item["tainted"] = bool(item["tainted"])
            steps.append(item)
        return steps

    def set_step_state(self, task_id: str, seq: int, new_state: str, reason: str = "") -> None:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT state, step_id FROM steps WHERE task_id = ? AND seq = ?", (task_id, seq)
            ).fetchone()
            if row is None:
                raise KeyError((task_id, seq))
            states.check_step_transition(row["state"], new_state)
            conn.execute(
                "UPDATE steps SET state = ?, reason = ? WHERE task_id = ? AND seq = ?",
                (new_state, reason[:500], task_id, seq),
            )
        self.add_event(task_id, "step_state",
                       {"step_id": row["step_id"], "state": new_state, "reason": reason[:300]})

    def set_step_meta(self, task_id: str, seq: int, *, risk: str | None = None,
                      tainted: bool | None = None) -> None:
        with self._connect() as conn:
            if risk is not None:
                conn.execute("UPDATE steps SET risk = ? WHERE task_id = ? AND seq = ?",
                             (risk, task_id, seq))
            if tainted is not None:
                conn.execute("UPDATE steps SET tainted = ? WHERE task_id = ? AND seq = ?",
                             (int(tainted), task_id, seq))

    def replace_remaining_steps(self, task_id: str, new_steps: list[PlanStep]) -> None:
        """Replanning: drop pending steps, keep history, append the new ones."""
        steps = self.get_steps(task_id)
        for step in steps:
            if step["state"] in {states.STEP_PENDING, states.STEP_FAILED,
                                 states.STEP_DENIED, states.STEP_UNKNOWN}:
                self.set_step_state(task_id, step["seq"], states.STEP_SKIPPED, "replaced by a new plan")
        next_seq = (steps[-1]["seq"] + 1) if steps else 0
        with self._connect() as conn:
            self._insert_steps(conn, task_id, new_steps, start_seq=next_seq)
        self.add_event(task_id, "replanned", {"new_steps": [s.id for s in new_steps]})

    def start_attempt(self, task_id: str, seq: int) -> int:
        with self._connect() as conn:
            conn.execute("UPDATE steps SET attempts = attempts + 1 WHERE task_id = ? AND seq = ?",
                         (task_id, seq))
            attempt = conn.execute("SELECT attempts FROM steps WHERE task_id = ? AND seq = ?",
                                   (task_id, seq)).fetchone()[0]
            conn.execute("INSERT INTO attempts (task_id, seq, attempt, started_at) VALUES (?, ?, ?, ?)",
                         (task_id, seq, attempt, self.clock()))
        return int(attempt)

    def finish_attempt(self, task_id: str, seq: int, attempt: int, outcome: str,
                       error_code: str | None = None, error: str | None = None) -> None:
        with self._connect() as conn:
            conn.execute(
                "UPDATE attempts SET finished_at = ?, outcome = ?, error_code = ?, error = ? "
                "WHERE task_id = ? AND seq = ? AND attempt = ?",
                (self.clock(), outcome, error_code, (error or "")[:500], task_id, seq, attempt),
            )

    def get_attempts(self, task_id: str) -> list[dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute("SELECT * FROM attempts WHERE task_id = ? ORDER BY seq, attempt",
                                (task_id,)).fetchall()
        return [dict(r) for r in rows]

    # ---- results ---------------------------------------------------------

    def save_result(self, task_id: str, step_id: str, result: Any, *, max_chars: int,
                    untrusted: bool) -> dict[str, Any]:
        """Store a bounded copy of a step's result. Returns the stored form."""
        data = result.data if isinstance(result.data, dict) else {}
        data_json = json.dumps(data, default=str, ensure_ascii=False)
        truncated = len(data_json) > max_chars
        if truncated:
            data = {"_truncated": True, "preview": data_json[:max_chars]}
            data_json = json.dumps(data, ensure_ascii=False)
        stored = {
            "ok": bool(result.ok),
            "speech": str(result.speech)[:max_chars],
            "display": str(result.display)[:max_chars],
            "data": data,
        }
        with self._connect() as conn:
            conn.execute(
                "INSERT OR REPLACE INTO results (task_id, step_id, ok, speech, display, data_json, "
                "changed_json, verified, truncated, untrusted) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (task_id, step_id, int(stored["ok"]), stored["speech"], stored["display"], data_json,
                 json.dumps(list(getattr(result, "changed", ()) or ())),
                 None if result.verified is None else int(result.verified),
                 int(truncated), int(untrusted)),
            )
        return stored

    def get_results(self, task_id: str) -> dict[str, dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute("SELECT * FROM results WHERE task_id = ?", (task_id,)).fetchall()
        out = {}
        for row in rows:
            out[row["step_id"]] = {
                "ok": bool(row["ok"]),
                "speech": row["speech"],
                "display": row["display"],
                "data": json.loads(row["data_json"]),
                "changed": json.loads(row["changed_json"]),
                "verified": None if row["verified"] is None else bool(row["verified"]),
                "truncated": bool(row["truncated"]),
                "untrusted": bool(row["untrusted"]),
            }
        return out

    # ---- approvals and events -------------------------------------------

    def record_approval(self, task_id: str, step_id: str, approval_id: str, summary: str,
                        provenance: str = "") -> None:
        with self._connect() as conn:
            conn.execute(
                "INSERT OR REPLACE INTO approvals (task_id, step_id, approval_id, summary, "
                "provenance, created_at) VALUES (?, ?, ?, ?, ?, ?)",
                (task_id, step_id, approval_id, summary[:500], provenance[:300], self.clock()),
            )

    def set_approval_outcome(self, task_id: str, approval_id: str, outcome: str) -> None:
        with self._connect() as conn:
            conn.execute("UPDATE approvals SET outcome = ? WHERE task_id = ? AND approval_id = ?",
                         (outcome, task_id, approval_id))

    def get_approvals(self, task_id: str) -> list[dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute("SELECT * FROM approvals WHERE task_id = ? ORDER BY created_at",
                                (task_id,)).fetchall()
        return [dict(r) for r in rows]

    def add_event(self, task_id: str, kind: str, payload: dict[str, Any]) -> None:
        with self._connect() as conn:
            conn.execute("INSERT INTO events (task_id, time, kind, payload_json) VALUES (?, ?, ?, ?)",
                         (task_id, self.clock(), kind, json.dumps(payload, default=str)))

    def get_events(self, task_id: str) -> list[dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute("SELECT * FROM events WHERE task_id = ? ORDER BY id",
                                (task_id,)).fetchall()
        return [{**dict(r), "payload": json.loads(r["payload_json"])} for r in rows]
