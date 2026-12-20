"""Append-only, redacted, size-rotated audit log (doc 06 section 6).

Each line is one JSON object: time, task/step ids, agent, tool, risk,
redacted argument summary, approval id, outcome, error code, duration and
what changed. The log only appends; there is no API to edit or delete
entries. Rotation renames the full file to ``.1`` (shifting older ones).
"""

from __future__ import annotations

from datetime import datetime, timezone
import json
import os
from pathlib import Path
import re
import threading
from typing import Any, Iterable

_SECRET_KEY = re.compile(
    r"(pass(word|phrase)?|secret|token|api[_-]?key|credential|auth|cookie|private|pin|otp)",
    re.IGNORECASE,
)
_SECRET_VALUE = re.compile(
    r"(sk-[A-Za-z0-9_-]{8,}|sk-or-[A-Za-z0-9_-]{8,}|ghp_[A-Za-z0-9]{20,}|"
    r"AKIA[0-9A-Z]{16}|eyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]+|"
    r"-----BEGIN [A-Z ]*PRIVATE KEY-----)"
)
MAX_VALUE_CHARS = 120
REDACTED = "[redacted]"


def redact(value: Any, key: str = "", depth: int = 0) -> Any:
    """Return a copy of ``value`` safe to write to the log."""
    if key and _SECRET_KEY.search(key):
        return REDACTED
    if depth > 4:
        return "[nested]"
    if isinstance(value, dict):
        return {str(k): redact(v, str(k), depth + 1) for k, v in list(value.items())[:40]}
    if isinstance(value, (list, tuple)):
        return [redact(v, key, depth + 1) for v in list(value)[:40]]
    if isinstance(value, str):
        text = _SECRET_VALUE.sub(REDACTED, value)
        if len(text) > MAX_VALUE_CHARS:
            text = text[:MAX_VALUE_CHARS] + f"... ({len(value)} chars)"
        return text
    if value is None or isinstance(value, (bool, int, float)):
        return value
    return redact(str(value), key, depth + 1)


class AuditLog:
    """Thread-safe JSON-lines audit log with size rotation."""

    def __init__(self, path: str | Path, *, max_bytes: int = 1_000_000, backups: int = 3):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.max_bytes = int(max_bytes)
        self.backups = max(1, int(backups))
        self._lock = threading.Lock()

    def record(self, **fields: Any) -> dict[str, Any]:
        entry: dict[str, Any] = {
            "time": datetime.now(timezone.utc).isoformat(timespec="milliseconds"),
        }
        for key, value in fields.items():
            if key == "arguments":
                entry["arguments"] = redact(value or {})
            else:
                entry[key] = redact(value, key if key not in {"approval_id", "task_id", "step_id"} else "")
        line = json.dumps(entry, ensure_ascii=False, default=str)
        with self._lock:
            self._rotate_if_needed(len(line.encode("utf-8")) + 1)
            with open(self.path, "a", encoding="utf-8", newline="\n") as handle:
                handle.write(line + "\n")
        return entry

    def read_recent(self, limit: int = 100, *, task_id: str | None = None) -> list[dict[str, Any]]:
        """Return the newest entries (oldest first), optionally for one task."""
        entries: list[dict[str, Any]] = []
        for path in self._files_oldest_first():
            try:
                lines = path.read_text(encoding="utf-8").splitlines()
            except OSError:
                continue
            for line in lines:
                try:
                    item = json.loads(line)
                except json.JSONDecodeError:
                    continue
                if task_id is None or item.get("task_id") == task_id:
                    entries.append(item)
        return entries[-limit:]

    def _files_oldest_first(self) -> Iterable[Path]:
        for index in range(self.backups, 0, -1):
            candidate = self.path.with_name(f"{self.path.name}.{index}")
            if candidate.exists():
                yield candidate
        if self.path.exists():
            yield self.path

    def _rotate_if_needed(self, incoming: int) -> None:
        try:
            size = self.path.stat().st_size
        except FileNotFoundError:
            return
        if size + incoming <= self.max_bytes:
            return
        oldest = self.path.with_name(f"{self.path.name}.{self.backups}")
        if oldest.exists():
            oldest.unlink()
        for index in range(self.backups - 1, 0, -1):
            src = self.path.with_name(f"{self.path.name}.{index}")
            if src.exists():
                os.replace(src, self.path.with_name(f"{self.path.name}.{index + 1}"))
        os.replace(self.path, self.path.with_name(f"{self.path.name}.1"))
