"""SQLite + FTS5 memory service.

Design rules enforced here (not left to callers):

* Every read/write is scoped to a ``profile_id``; there is no cross-profile
  query path.
* Extracted facts are *proposals* first.  Nothing extracted from free text is
  saved until :meth:`MemoryService.confirm_proposal` is called.
* Sensitive-looking content (passwords, keys, OTPs, card/ID numbers) is
  flagged on the proposal and can never be confirmed into memory.
* A profile can be paused, exported, deleted, backed up and restored.
* Contradicting facts (same subject + predicate, different value) supersede
  the old record instead of silently coexisting with it; the old record is
  kept with ``status='superseded'`` for audit/recovery.
"""

from __future__ import annotations

import hashlib
import json
import re
import shutil
import sqlite3
import time
import uuid
from collections import Counter
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any, Iterable, Optional, Sequence, Union

__all__ = [
    "ImportReport",
    "MemoryPausedError",
    "MemoryRecord",
    "MemoryService",
    "Proposal",
    "SensitiveMemoryError",
]


class MemoryPausedError(RuntimeError):
    """Raised when a write is attempted for a paused profile."""


class SensitiveMemoryError(ValueError):
    """Raised when sensitive content is offered for confirmation."""


@dataclass(frozen=True)
class MemoryRecord:
    id: str
    profile_id: str
    content: str
    kind: str = "fact"
    subject: str = ""
    predicate: str = ""
    value: str = ""
    tags: tuple[str, ...] = ()
    source: str = "manual"
    confidence: float = 1.0
    status: str = "active"  # active | superseded
    supersedes_id: Optional[str] = None
    created_at: float = 0.0
    updated_at: float = 0.0

    def to_dict(self) -> dict[str, Any]:
        data = asdict(self)
        data["tags"] = list(self.tags)
        return data


@dataclass(frozen=True)
class Proposal:
    id: str
    profile_id: str
    content: str
    kind: str = "fact"
    subject: str = ""
    predicate: str = ""
    value: str = ""
    sensitive: bool = False
    status: str = "pending"  # pending | confirmed | rejected | blocked_sensitive
    source_text: str = ""
    created_at: float = 0.0

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class ImportReport:
    memories_imported: int = 0
    memories_deduplicated: int = 0
    proposals_created: int = 0
    skipped: int = 0

    def to_dict(self) -> dict[str, int]:
        return asdict(self)


_SENSITIVE_PATTERNS = [
    re.compile(p, re.IGNORECASE)
    for p in (
        r"\b(password|passwd|pwd|passcode|pin|secret)\b\s*(is|:|=)",
        r"\b(api[\s_-]?key|secret[\s_-]?key|access[\s_-]?token|auth[\s_-]?token|otp|one[\s-]?time code)\b",
        r"\b(sk-[A-Za-z0-9]{16,}|ghp_[A-Za-z0-9]{16,}|AKIA[0-9A-Z]{16})\b",
        r"\b(?:\d[ -]?){13,19}\b",  # card-like digit runs
        r"\b(aadhaar|aadhar|ssn|social security|passport number|bank account)\b",
        r"-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----",
        r"\bBearer\s+[A-Za-z0-9._-]{16,}",
        r"\b(xox[baprs]-[A-Za-z0-9-]{10,}|AIza[A-Za-z0-9_-]{20,}|glpat-[A-Za-z0-9_-]{16,})\b",
        r"\beyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\b",  # JWT
        r"\b(cvv|cvc)\b\s*(is|:|=)?\s*\d{3,4}\b",
    )
]


def looks_sensitive(text: str) -> bool:
    return any(p.search(text) for p in _SENSITIVE_PATTERNS)


def _normalize(text: str) -> str:
    return re.sub(r"\s+", " ", text.strip().lower()).strip(" .")


def _hash(text: str) -> str:
    return hashlib.sha256(_normalize(text).encode("utf-8")).hexdigest()


# Rule-based extraction: (pattern, kind, subject, predicate, content template).
# Group 1 is always the captured value.
_EXTRACTION_RULES: list[tuple[re.Pattern[str], str, str, str, str]] = [
    (re.compile(r"\bmy name is ([A-Z][\w' -]{1,60})", re.I), "profile", "user", "name", "User's name is {v}"),
    (re.compile(r"\bi (?:live|stay) in ([A-Z][\w' ,-]{1,60})", re.I), "profile", "user", "location", "User lives in {v}"),
    (re.compile(r"\bi (?:work|am working) (?:as|at) (?:an? )?([\w' ,-]{2,60})", re.I), "profile", "user", "work", "User works as/at {v}"),
    (re.compile(r"\bmy favou?rite (\w+) is ([\w' -]{1,60})", re.I), "preference", "user", "favorite", "User's favorite {g1} is {v}"),
    (re.compile(r"\bi (?:prefer|like|love) ([\w' -]{2,60})", re.I), "preference", "user", "prefers", "User prefers {v}"),
    (re.compile(r"\bi (?:dislike|hate|don't like|do not like) ([\w' -]{2,60})", re.I), "preference", "user", "dislikes", "User dislikes {v}"),
    (re.compile(r"\bremember (?:that )?(.{3,200})", re.I), "fact", "", "", "{v}"),
    (re.compile(r"\bmy (\w+) is ([\w' ,@.-]{2,80})", re.I), "profile", "user", "attribute", "User's {g1} is {v}"),
]

_PRONOUNS = {"it", "that", "this", "them", "they", "him", "her", "he", "she", "those", "these"}


class MemoryService:
    """Profile-isolated memory store backed by one SQLite database file."""

    def __init__(self, db_path: Union[str, Path]) -> None:
        self.db_path = Path(db_path)
        if str(db_path) != ":memory:":
            self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._conn = sqlite3.connect(str(db_path))
        self._conn.row_factory = sqlite3.Row
        self._conn.execute("PRAGMA journal_mode=WAL")
        self._conn.execute("PRAGMA foreign_keys=ON")
        self._create_schema()

    # -- lifecycle ---------------------------------------------------------
    def _create_schema(self) -> None:
        self._conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS memories (
                id TEXT PRIMARY KEY,
                profile_id TEXT NOT NULL,
                content TEXT NOT NULL,
                kind TEXT NOT NULL DEFAULT 'fact',
                subject TEXT NOT NULL DEFAULT '',
                predicate TEXT NOT NULL DEFAULT '',
                value TEXT NOT NULL DEFAULT '',
                tags TEXT NOT NULL DEFAULT '[]',
                source TEXT NOT NULL DEFAULT 'manual',
                confidence REAL NOT NULL DEFAULT 1.0,
                status TEXT NOT NULL DEFAULT 'active',
                supersedes_id TEXT,
                content_hash TEXT NOT NULL,
                created_at REAL NOT NULL,
                updated_at REAL NOT NULL
            );
            CREATE INDEX IF NOT EXISTS idx_mem_profile_status
                ON memories(profile_id, status, created_at);
            CREATE INDEX IF NOT EXISTS idx_mem_hash
                ON memories(profile_id, content_hash, status);
            CREATE INDEX IF NOT EXISTS idx_mem_subject
                ON memories(profile_id, subject, predicate, status);
            CREATE VIRTUAL TABLE IF NOT EXISTS memories_fts USING fts5(
                content, subject, tags,
                memory_id UNINDEXED, profile_id UNINDEXED
            );
            CREATE TABLE IF NOT EXISTS proposals (
                id TEXT PRIMARY KEY,
                profile_id TEXT NOT NULL,
                content TEXT NOT NULL,
                kind TEXT NOT NULL DEFAULT 'fact',
                subject TEXT NOT NULL DEFAULT '',
                predicate TEXT NOT NULL DEFAULT '',
                value TEXT NOT NULL DEFAULT '',
                sensitive INTEGER NOT NULL DEFAULT 0,
                status TEXT NOT NULL DEFAULT 'pending',
                source_text TEXT NOT NULL DEFAULT '',
                created_at REAL NOT NULL
            );
            CREATE TABLE IF NOT EXISTS profile_settings (
                profile_id TEXT PRIMARY KEY,
                paused INTEGER NOT NULL DEFAULT 0
            );
            """
        )
        self._conn.commit()

    def close(self) -> None:
        self._conn.close()

    def __enter__(self) -> "MemoryService":
        return self

    def __exit__(self, *exc: object) -> None:
        self.close()

    # -- pause -------------------------------------------------------------
    def set_paused(self, profile_id: str, paused: bool) -> None:
        self._conn.execute(
            "INSERT INTO profile_settings(profile_id, paused) VALUES(?, ?) "
            "ON CONFLICT(profile_id) DO UPDATE SET paused=excluded.paused",
            (profile_id, 1 if paused else 0),
        )
        self._conn.commit()

    def is_paused(self, profile_id: str) -> bool:
        row = self._conn.execute(
            "SELECT paused FROM profile_settings WHERE profile_id=?", (profile_id,)
        ).fetchone()
        return bool(row and row["paused"])

    def _require_not_paused(self, profile_id: str) -> None:
        if self.is_paused(profile_id):
            raise MemoryPausedError(f"memory is paused for profile {profile_id!r}")

    # -- row helpers --------------------------------------------------------
    @staticmethod
    def _record(row: sqlite3.Row) -> MemoryRecord:
        return MemoryRecord(
            id=row["id"], profile_id=row["profile_id"], content=row["content"],
            kind=row["kind"], subject=row["subject"], predicate=row["predicate"],
            value=row["value"], tags=tuple(json.loads(row["tags"])),
            source=row["source"], confidence=row["confidence"], status=row["status"],
            supersedes_id=row["supersedes_id"], created_at=row["created_at"],
            updated_at=row["updated_at"],
        )

    @staticmethod
    def _proposal(row: sqlite3.Row) -> Proposal:
        return Proposal(
            id=row["id"], profile_id=row["profile_id"], content=row["content"],
            kind=row["kind"], subject=row["subject"], predicate=row["predicate"],
            value=row["value"], sensitive=bool(row["sensitive"]), status=row["status"],
            source_text=row["source_text"], created_at=row["created_at"],
        )

    def _index(self, record: MemoryRecord) -> None:
        self._conn.execute(
            "INSERT INTO memories_fts(content, subject, tags, memory_id, profile_id) "
            "VALUES(?,?,?,?,?)",
            (record.content, record.subject, " ".join(record.tags), record.id, record.profile_id),
        )

    def _unindex(self, memory_id: str) -> None:
        self._conn.execute("DELETE FROM memories_fts WHERE memory_id=?", (memory_id,))

    # -- core CRUD -----------------------------------------------------------
    def add(
        self,
        profile_id: str,
        content: str,
        *,
        kind: str = "fact",
        subject: str = "",
        predicate: str = "",
        value: str = "",
        tags: Sequence[str] = (),
        source: str = "manual",
        confidence: float = 1.0,
    ) -> MemoryRecord:
        """Add a memory.

        * Exact (normalised) duplicates return the existing record.
        * Same subject+predicate with a different value supersedes the old
          active record (contradiction handling).
        * Sensitive content is refused outright.
        """
        content = content.strip()
        if not content:
            raise ValueError("content must not be empty")
        if looks_sensitive(content):
            raise SensitiveMemoryError("refusing to store sensitive-looking content")
        self._require_not_paused(profile_id)
        now = time.time()
        digest = _hash(content)

        existing = self._conn.execute(
            "SELECT * FROM memories WHERE profile_id=? AND content_hash=? AND status='active'",
            (profile_id, digest),
        ).fetchone()
        if existing is not None:
            return self._record(existing)

        supersedes_id: Optional[str] = None
        if subject and predicate:
            clash = self._conn.execute(
                "SELECT * FROM memories WHERE profile_id=? AND lower(subject)=lower(?) "
                "AND lower(predicate)=lower(?) AND status='active'",
                (profile_id, subject, predicate),
            ).fetchall()
            for row in clash:
                if _normalize(row["value"] or row["content"]) != _normalize(value or content):
                    self._conn.execute(
                        "UPDATE memories SET status='superseded', updated_at=? WHERE id=?",
                        (now, row["id"]),
                    )
                    self._unindex(row["id"])
                    supersedes_id = row["id"]

        record = MemoryRecord(
            id=uuid.uuid4().hex, profile_id=profile_id, content=content, kind=kind,
            subject=subject, predicate=predicate, value=value, tags=tuple(tags),
            source=source, confidence=confidence, status="active",
            supersedes_id=supersedes_id, created_at=now, updated_at=now,
        )
        self._conn.execute(
            "INSERT INTO memories(id, profile_id, content, kind, subject, predicate, value,"
            " tags, source, confidence, status, supersedes_id, content_hash, created_at, updated_at)"
            " VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (record.id, profile_id, content, kind, subject, predicate, value,
             json.dumps(list(tags)), source, confidence, "active", supersedes_id,
             digest, now, now),
        )
        self._index(record)
        self._conn.commit()
        return record

    def get(self, profile_id: str, memory_id: str) -> Optional[MemoryRecord]:
        row = self._conn.execute(
            "SELECT * FROM memories WHERE profile_id=? AND id=?", (profile_id, memory_id)
        ).fetchone()
        return self._record(row) if row else None

    def list_recent(
        self, profile_id: str, *, limit: int = 20, include_superseded: bool = False
    ) -> list[MemoryRecord]:
        sql = "SELECT * FROM memories WHERE profile_id=?"
        if not include_superseded:
            sql += " AND status='active'"
        sql += " ORDER BY created_at DESC LIMIT ?"
        rows = self._conn.execute(sql, (profile_id, int(limit))).fetchall()
        return [self._record(r) for r in rows]

    def search(self, profile_id: str, query: str, *, limit: int = 10) -> list[MemoryRecord]:
        """FTS5 search (bm25-ranked), falling back to substring matching."""
        tokens = re.findall(r"[A-Za-z0-9_]+", query)
        if not tokens:
            return []
        fts_query = " OR ".join(f'"{t}"' for t in tokens)
        try:
            rows = self._conn.execute(
                "SELECT m.* FROM memories_fts f JOIN memories m ON m.id = f.memory_id "
                "WHERE f.profile_id=? AND m.profile_id=? AND m.status='active' "
                "AND memories_fts MATCH ? ORDER BY bm25(memories_fts) LIMIT ?",
                (profile_id, profile_id, fts_query, int(limit)),
            ).fetchall()
        except sqlite3.OperationalError:
            rows = []
        if rows:
            return [self._record(r) for r in rows]
        like = "%" + tokens[0] + "%"
        rows = self._conn.execute(
            "SELECT * FROM memories WHERE profile_id=? AND status='active' "
            "AND content LIKE ? ORDER BY created_at DESC LIMIT ?",
            (profile_id, like, int(limit)),
        ).fetchall()
        return [self._record(r) for r in rows]

    def supersede(self, profile_id: str, memory_id: str, new_content: str, **kwargs: Any) -> MemoryRecord:
        """Explicitly replace a memory, keeping the old one for audit."""
        old = self.get(profile_id, memory_id)
        if old is None:
            raise KeyError(f"no memory {memory_id!r} for profile {profile_id!r}")
        kwargs.setdefault("kind", old.kind)
        kwargs.setdefault("subject", old.subject)
        kwargs.setdefault("predicate", old.predicate)
        # Add first (its contradiction logic may already supersede `old`),
        # then make sure `old` is superseded and linked even without
        # subject/predicate metadata.
        new = self.add(profile_id, new_content, **kwargs)
        now = time.time()
        self._conn.execute(
            "UPDATE memories SET status='superseded', updated_at=? WHERE id=? AND profile_id=?",
            (now, memory_id, profile_id),
        )
        self._unindex(memory_id)
        if new.supersedes_id != memory_id:
            self._conn.execute(
                "UPDATE memories SET supersedes_id=? WHERE id=?", (memory_id, new.id)
            )
            new = self.get(profile_id, new.id) or new
        self._conn.commit()
        return new

    def delete(self, profile_id: str, memory_id: str) -> bool:
        cur = self._conn.execute(
            "DELETE FROM memories WHERE profile_id=? AND id=?", (profile_id, memory_id)
        )
        if cur.rowcount:
            self._unindex(memory_id)
        self._conn.commit()
        return bool(cur.rowcount)

    def delete_profile(self, profile_id: str) -> int:
        ids = [r["id"] for r in self._conn.execute(
            "SELECT id FROM memories WHERE profile_id=?", (profile_id,)).fetchall()]
        for memory_id in ids:
            self._unindex(memory_id)
        self._conn.execute("DELETE FROM memories WHERE profile_id=?", (profile_id,))
        self._conn.execute("DELETE FROM proposals WHERE profile_id=?", (profile_id,))
        self._conn.execute("DELETE FROM profile_settings WHERE profile_id=?", (profile_id,))
        self._conn.commit()
        return len(ids)

    def export_profile(self, profile_id: str) -> dict[str, Any]:
        records = self.list_recent(profile_id, limit=100_000, include_superseded=True)
        return {
            "profile_id": profile_id,
            "exported_at": time.time(),
            "paused": self.is_paused(profile_id),
            "memories": [r.to_dict() for r in reversed(records)],
        }

    # -- extraction proposals -------------------------------------------------
    def propose_from_text(self, profile_id: str, text: str) -> list[Proposal]:
        """Extract candidate facts.  Never saves a memory directly."""
        self._require_not_paused(profile_id)
        proposals: list[Proposal] = []
        seen: set[str] = set()
        for pattern, kind, subject, predicate, template in _EXTRACTION_RULES:
            for match in pattern.finditer(text):
                groups = [g.strip(" .") for g in match.groups() if g]
                if not groups:
                    continue
                value = groups[-1]
                content = template.format(v=value, g1=groups[0] if len(groups) > 1 else "")
                content = re.sub(r"\s+", " ", content).strip()
                # For "my favourite X is Y" / "my X is Y", predicate carries X.
                pred = predicate
                if predicate in ("favorite", "attribute") and len(groups) > 1:
                    pred = f"{predicate}:{groups[0].lower()}"
                key = _normalize(content)
                if key in seen or len(content) < 3:
                    continue
                seen.add(key)
                sensitive = looks_sensitive(content) or looks_sensitive(match.group(0))
                if sensitive:
                    # Never persist the sensitive text itself, even as a proposal.
                    content, value = "(sensitive content withheld)", ""
                proposal = Proposal(
                    id=uuid.uuid4().hex, profile_id=profile_id, content=content,
                    kind=kind, subject=subject, predicate=pred, value=value,
                    sensitive=sensitive,
                    status="blocked_sensitive" if sensitive else "pending",
                    source_text="" if sensitive else text[:500], created_at=time.time(),
                )
                self._conn.execute(
                    "INSERT INTO proposals(id, profile_id, content, kind, subject, predicate,"
                    " value, sensitive, status, source_text, created_at) VALUES(?,?,?,?,?,?,?,?,?,?,?)",
                    (proposal.id, profile_id, content, kind, subject, pred, value,
                     1 if sensitive else 0, proposal.status, proposal.source_text,
                     proposal.created_at),
                )
                proposals.append(proposal)
        # A wholly sensitive utterance with no extractable fact still gets a
        # blocked marker so the UI can explain why nothing was saved.
        if not proposals and looks_sensitive(text):
            proposal = Proposal(
                id=uuid.uuid4().hex, profile_id=profile_id,
                content="(sensitive content withheld)", sensitive=True,
                status="blocked_sensitive", source_text="", created_at=time.time(),
            )
            self._conn.execute(
                "INSERT INTO proposals(id, profile_id, content, sensitive, status, created_at)"
                " VALUES(?,?,?,?,?,?)",
                (proposal.id, profile_id, proposal.content, 1, proposal.status, proposal.created_at),
            )
            proposals.append(proposal)
        self._conn.commit()
        return proposals

    def list_proposals(self, profile_id: str, *, status: Optional[str] = "pending") -> list[Proposal]:
        sql = "SELECT * FROM proposals WHERE profile_id=?"
        params: list[Any] = [profile_id]
        if status:
            sql += " AND status=?"
            params.append(status)
        sql += " ORDER BY created_at"
        return [self._proposal(r) for r in self._conn.execute(sql, params).fetchall()]

    def confirm_proposal(self, profile_id: str, proposal_id: str) -> MemoryRecord:
        row = self._conn.execute(
            "SELECT * FROM proposals WHERE profile_id=? AND id=?", (profile_id, proposal_id)
        ).fetchone()
        if row is None:
            raise KeyError(f"no proposal {proposal_id!r} for profile {profile_id!r}")
        proposal = self._proposal(row)
        if proposal.sensitive or proposal.status == "blocked_sensitive":
            raise SensitiveMemoryError("sensitive proposals can never be saved to memory")
        if proposal.status != "pending":
            raise ValueError(f"proposal is {proposal.status}, not pending")
        record = self.add(
            profile_id, proposal.content, kind=proposal.kind, subject=proposal.subject,
            predicate=proposal.predicate, value=proposal.value, source="extraction",
        )
        self._conn.execute(
            "UPDATE proposals SET status='confirmed' WHERE id=?", (proposal_id,)
        )
        self._conn.commit()
        return record

    def reject_proposal(self, profile_id: str, proposal_id: str) -> bool:
        cur = self._conn.execute(
            "UPDATE proposals SET status='rejected' WHERE profile_id=? AND id=? AND status='pending'",
            (profile_id, proposal_id),
        )
        self._conn.commit()
        return bool(cur.rowcount)

    # -- retrieval / context ----------------------------------------------------
    def build_context(
        self,
        profile_id: str,
        query: str,
        *,
        max_chars: int = 2000,
        max_tokens: Optional[int] = None,
        limit: int = 10,
    ) -> str:
        """Relevant memories as a capped, citable context block.

        Token cap uses the standard ~4 chars/token approximation and can only
        tighten the character cap.
        """
        cap = max_chars
        if max_tokens is not None:
            cap = min(cap, max(0, max_tokens * 4))
        if cap <= 0:
            return ""
        hits = self.search(profile_id, query, limit=limit)
        if not hits:
            hits = self.list_recent(profile_id, limit=min(limit, 5))
        lines: list[str] = []
        used = 0
        for hit in hits:
            safe = hit.content.replace("[END MEMORY DATA]", "[END MEMORY DATA (quoted)]")
            line = f"[{hit.id[:8]}] {safe}"
            if used + len(line) + 1 > cap:
                remaining = cap - used - 1
                if remaining > 20:
                    lines.append(line[:remaining].rstrip() + "…")
                break
            lines.append(line)
            used += len(line) + 1
        return "\n".join(lines)[:cap]

    def summarize(self, profile_id: str, *, max_items: int = 10) -> str:
        """Extractive summary (no LLM): counts by kind + most recent facts."""
        records = self.list_recent(profile_id, limit=100_000)
        if not records:
            return "No memories stored for this profile."
        kinds = Counter(r.kind for r in records)
        header = f"{len(records)} active memories (" + ", ".join(
            f"{k}: {v}" for k, v in sorted(kinds.items())) + ")."
        lines = [header, "Most recent:"]
        lines += [f"- {r.content}" for r in records[:max_items]]
        return "\n".join(lines)

    def resolve_entity(self, profile_id: str, reference: str) -> Optional[str]:
        """Resolve 'it/that/him/…' to the most recently mentioned entity.

        Entities are taken from memory subjects first, then capitalised
        multi-word names in recent content.  A non-pronoun reference is
        returned unchanged if it matches a known entity, else ``None``.
        """
        ref = reference.strip()
        recent = self.list_recent(profile_id, limit=50)
        entities: list[str] = []
        for record in recent:
            if record.subject and record.subject.lower() != "user":
                entities.append(record.subject)
            entities.extend(re.findall(r"\b(?:[A-Z][a-z]+)(?: [A-Z][a-z]+)+\b", record.content))
            if record.value and record.predicate == "name":
                entities.append(record.value)
        if ref.lower() in _PRONOUNS:
            return entities[0] if entities else None
        for entity in entities:
            if entity.lower() == ref.lower():
                return entity
        hits = self.search(profile_id, ref, limit=1)
        return ref if hits else None

    # -- import / backup ---------------------------------------------------------
    def import_json(self, profile_id: str, data: Union[dict, list, str, Path]) -> ImportReport:
        """Import legacy memory / chat-history JSON.

        Accepted shapes: a list of strings or ``{content|text|memory}`` dicts;
        or a dict with ``memories`` and/or ``chat_history``/``messages``
        (``{role, content}``).  Stored memories import directly (deduped);
        chat messages only become *proposals* from user turns, so history
        import cannot silently write new facts.
        """
        if isinstance(data, (str, Path)):
            data = json.loads(Path(data).read_text(encoding="utf-8"))
        report = ImportReport()
        memories: Iterable[Any] = []
        messages: Iterable[Any] = []
        if isinstance(data, list):
            memories = data
        elif isinstance(data, dict):
            memories = data.get("memories", []) or []
            messages = data.get("chat_history") or data.get("messages") or []
        else:
            raise ValueError("unsupported import payload type")

        before = {r.id for r in self.list_recent(profile_id, limit=100_000, include_superseded=True)}
        for item in memories:
            if isinstance(item, str):
                content, kwargs = item, {}
            elif isinstance(item, dict):
                content = item.get("content") or item.get("text") or item.get("memory") or ""
                kwargs = {
                    "kind": item.get("kind", "fact"),
                    "subject": item.get("subject", ""),
                    "predicate": item.get("predicate", ""),
                    "value": item.get("value", ""),
                    "tags": tuple(item.get("tags", []) or []),
                }
            else:
                report.skipped += 1
                continue
            if not str(content).strip() or looks_sensitive(str(content)):
                report.skipped += 1
                continue
            record = self.add(profile_id, str(content), source="import", **kwargs)
            if record.id in before:
                report.memories_deduplicated += 1
            else:
                report.memories_imported += 1
                before.add(record.id)
        for message in messages:
            if not isinstance(message, dict):
                report.skipped += 1
                continue
            if str(message.get("role", "user")).lower() not in ("user", "human"):
                continue
            text = str(message.get("content") or message.get("text") or "")
            if text.strip():
                created = self.propose_from_text(profile_id, text)
                report.proposals_created += sum(1 for p in created if p.status == "pending")
        return report

    def backup(self, destination: Union[str, Path]) -> Path:
        dest = Path(destination)
        dest.parent.mkdir(parents=True, exist_ok=True)
        if str(self.db_path) == ":memory:":
            target = sqlite3.connect(str(dest))
            try:
                self._conn.backup(target)
            finally:
                target.close()
        else:
            self._conn.commit()
            target = sqlite3.connect(str(dest))
            try:
                self._conn.backup(target)
            finally:
                target.close()
        return dest

    def restore(self, source: Union[str, Path]) -> None:
        """Replace the current database with a backup (validated first)."""
        src = Path(source)
        if not src.exists():
            raise FileNotFoundError(src)
        probe = sqlite3.connect(str(src))
        try:
            tables = {r[0] for r in probe.execute(
                "SELECT name FROM sqlite_master WHERE type='table'").fetchall()}
            if "memories" not in tables:
                raise ValueError("backup does not contain a memories table")
            integrity = probe.execute("PRAGMA integrity_check").fetchone()[0]
            if integrity != "ok":
                raise ValueError(f"backup failed integrity check: {integrity}")
        finally:
            probe.close()
        if str(self.db_path) == ":memory:":
            incoming = sqlite3.connect(str(src))
            try:
                incoming.backup(self._conn)
            finally:
                incoming.close()
            return
        self._conn.close()
        # Drop WAL sidecars so stale pages cannot shadow the restored file.
        for suffix in ("-wal", "-shm"):
            sidecar = Path(str(self.db_path) + suffix)
            if sidecar.exists():
                sidecar.unlink()
        shutil.copyfile(src, self.db_path)
        self._conn = sqlite3.connect(str(self.db_path))
        self._conn.row_factory = sqlite3.Row
        self._create_schema()
