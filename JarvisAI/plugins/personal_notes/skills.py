"""Section 1 skills for personal notes and private journaling."""

from datetime import date
import json
import re
import sqlite3
from contextlib import contextmanager
import time
from typing import Any
import uuid

from sunday.plugins import PluginContext, PluginResult, skill


_PROMPTS = (
    "What was one highlight of your day today?",
    "What is one thing you are grateful for today?",
    "What took most of your energy today, and how do you feel about it?",
    "What is one small win you want to remember from today?",
)


@contextmanager
def _db_connect(ctx: PluginContext):
    path = ctx.profile_storage_path("notes_journal.db")
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path)
    conn.row_factory = sqlite3.Row
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS notes (
            id TEXT PRIMARY KEY,
            title TEXT NOT NULL,
            content TEXT NOT NULL,
            tags_json TEXT NOT NULL DEFAULT '[]',
            created_at REAL NOT NULL
        )
        """
    )
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS journal (
            id TEXT PRIMARY KEY,
            entry_date TEXT NOT NULL,
            mood TEXT NOT NULL DEFAULT '',
            entry TEXT NOT NULL,
            created_at REAL NOT NULL
        )
        """
    )
    conn.commit()
    try:
        yield conn
        conn.commit()
    finally:
        conn.close()


@skill(
    ability_id="0021",
    name="take_voice_note",
    description="Saves quick voice notes as text.",
    triggers=["take a quick note"],
    parameters={
        "type": "object",
        "properties": {
            "content": {"type": "string", "minLength": 1, "maxLength": 10000},
            "title": {"type": "string", "minLength": 1, "maxLength": 120},
            "tags": {"type": "array", "items": {"type": "string", "minLength": 1, "maxLength": 40}, "maxItems": 20},
        },
        "required": ["content"],
        "additionalProperties": False,
    },
    permissions=["files"],
)
def take_voice_note(params: dict[str, Any], ctx: PluginContext) -> PluginResult:
    content = params["content"].strip()
    title = params.get("title") or (content[:40].strip() + ("..." if len(content) > 40 else ""))
    tags = sorted({tag.strip().lower() for tag in params.get("tags", []) if tag.strip()})
    note_id = uuid.uuid4().hex[:10]
    with _db_connect(ctx) as conn:
        conn.execute(
            "INSERT INTO notes (id, title, content, tags_json, created_at) VALUES (?, ?, ?, ?, ?)",
            (note_id, title, content, json.dumps(tags), time.time()),
        )
    speech = f"Saved note '{title}'."
    return PluginResult(True, speech, speech, {"note_id": note_id, "title": title, "tags": tags})


@skill(
    ability_id="0022",
    name="search_notes",
    description="Tags and searches your notes.",
    triggers=["search my personal notes"],
    parameters={
        "type": "object",
        "properties": {
            "query": {"type": "string", "minLength": 1, "maxLength": 200},
            "tag": {"type": "string", "minLength": 1, "maxLength": 40},
            "note_id": {"type": "string", "minLength": 1, "maxLength": 64},
            "add_tags": {"type": "array", "items": {"type": "string", "minLength": 1, "maxLength": 40}, "maxItems": 10},
        },
        "required": [],
        "additionalProperties": False,
    },
    permissions=["files"],
)
def search_notes(params: dict[str, Any], ctx: PluginContext) -> PluginResult:
    with _db_connect(ctx) as conn:
        if params.get("note_id") and params.get("add_tags"):
            row = conn.execute("SELECT tags_json, title FROM notes WHERE id=?", (params["note_id"],)).fetchone()
            if row is None:
                return PluginResult(False, "Note not found.", "Note not found.")
            merged = sorted(set(json.loads(row["tags_json"])) | {t.strip().lower() for t in params["add_tags"] if t.strip()})
            conn.execute("UPDATE notes SET tags_json=? WHERE id=?", (json.dumps(merged), params["note_id"]))
            return PluginResult(True, f"Updated tags for '{row['title']}'.", f"Tags: {', '.join(merged)}", {"tags": merged})
        rows = conn.execute("SELECT id, title, content, tags_json FROM notes ORDER BY created_at DESC").fetchall()
    query = (params.get("query") or "").strip().casefold()
    tag = (params.get("tag") or "").strip().casefold()
    matches = []
    for row in rows:
        tags = json.loads(row["tags_json"])
        if tag and tag not in tags:
            continue
        if query and query not in row["title"].casefold() and query not in row["content"].casefold():
            continue
        matches.append({"id": row["id"], "title": row["title"], "content": row["content"], "tags": tags})
    if not matches:
        return PluginResult(True, "No matching notes found.", "No matching notes.", {"notes": []})
    titles = ", ".join(m["title"] for m in matches[:5])
    return PluginResult(True, f"Found {len(matches)} note(s): {titles}.", titles, {"notes": matches})


@skill(
    ability_id="0023",
    name="clean_note",
    description="Turns rambling notes into a clean summary.",
    triggers=["clean up my last note"],
    parameters={
        "type": "object",
        "properties": {
            "text": {"type": "string", "minLength": 1, "maxLength": 10000},
            "note_id": {"type": "string", "minLength": 1, "maxLength": 64},
        },
        "required": [],
        "additionalProperties": False,
    },
    permissions=["files"],
)
def clean_note(params: dict[str, Any], ctx: PluginContext) -> PluginResult:
    raw_text = params.get("text", "").strip()
    note_id = params.get("note_id")
    if not raw_text:
        with _db_connect(ctx) as conn:
            row = (
                conn.execute("SELECT id, content FROM notes WHERE id=?", (note_id,)).fetchone()
                if note_id
                else conn.execute("SELECT id, content FROM notes ORDER BY created_at DESC LIMIT 1").fetchone()
            )
            if row is None:
                return PluginResult(False, "No note found to clean.", "No note found.")
            note_id = row["id"]
            raw_text = row["content"]
    # Remove only standalone filler at phrase boundaries; never delete
    # meaningful words like "like"/"actually" inside a sentence (0023).
    cleaned = re.sub(r"(?:^|(?<=[.!?\n]))\s*(?:um+|uh+|you know|so yeah)[,\s]+", " ", raw_text, flags=re.IGNORECASE)
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    parts = [s.strip(" ,;") for s in re.split(r"[.!?\n]+|\band also\b", cleaned, flags=re.IGNORECASE) if s.strip(" ,;")]
    seen = set()
    bullets = []
    for part in parts:
        norm = part.casefold()
        if norm not in seen:
            seen.add(norm)
            bullets.append(part[0].upper() + part[1:] if len(part) > 1 else part.upper())
    summary = "\n".join(f"- {b}" for b in bullets) if bullets else f"- {cleaned}"
    if note_id:
        with _db_connect(ctx) as conn:
            conn.execute("UPDATE notes SET content=? WHERE id=?", (summary, note_id))
    if 0 < len(bullets) <= 3:
        speech = "Cleaned note: " + "; ".join(bullets) + "."
    else:
        speech = f"Cleaned note into {len(bullets)} point(s)."
    return PluginResult(True, speech, summary, {"bullets": bullets, "summary": summary})


@skill(
    ability_id="0024",
    name="journal_entry",
    description="Prompts a daily journal entry and stores it privately.",
    triggers=["give me today's journal prompt"],
    parameters={
        "type": "object",
        "properties": {
            "action": {"type": "string", "enum": ["prompt", "write", "list"]},
            "entry": {"type": "string", "minLength": 1, "maxLength": 10000},
            "entry_date": {"type": "string", "minLength": 10, "maxLength": 10},
            "mood": {"type": "string", "minLength": 1, "maxLength": 40},
        },
        "required": ["action"],
        "additionalProperties": False,
    },
    permissions=["files"],
)
def journal_entry(params: dict[str, Any], ctx: PluginContext) -> PluginResult:
    action = params["action"]
    if action == "prompt":
        idx = date.today().toordinal() % len(_PROMPTS)
        prompt = _PROMPTS[idx]
        return PluginResult(True, prompt, prompt, {"prompt": prompt})
    if action == "write":
        text = params.get("entry", "").strip()
        if not text:
            return PluginResult(False, "Please share what you'd like to record in your journal.", "Missing entry.")
        entry_date = params.get("entry_date") or date.today().isoformat()
        mood = params.get("mood", "").strip()
        jid = uuid.uuid4().hex[:10]
        with _db_connect(ctx) as conn:
            conn.execute(
                "INSERT INTO journal (id, entry_date, mood, entry, created_at) VALUES (?, ?, ?, ?, ?)",
                (jid, entry_date, mood, text, time.time()),
            )
        return PluginResult(True, f"Saved your private journal entry for {entry_date}.", "Journal entry saved.", {"entry_id": jid, "entry_date": entry_date})
    with _db_connect(ctx) as conn:
        rows = conn.execute("SELECT entry_date, mood, entry FROM journal ORDER BY entry_date DESC, created_at DESC LIMIT 10").fetchall()
    entries = [dict(r) for r in rows]
    if not entries:
        return PluginResult(True, "Your journal has no entries yet.", "No journal entries.", {"entries": []})
    summary = "; ".join(f"{e['entry_date']}: {e['entry'][:60]}" for e in entries[:3])
    return PluginResult(True, f"Recent journal entries: {summary}.", summary, {"entries": entries})


@skill(
    ability_id="0025",
    name="memory_lane",
    description="Shows what you wrote on this day last year.",
    triggers=["show my memory lane for today"],
    parameters={
        "type": "object",
        "properties": {"reference_date": {"type": "string", "minLength": 10, "maxLength": 10}},
        "required": [],
        "additionalProperties": False,
    },
    permissions=["files"],
)
def memory_lane(params: dict[str, Any], ctx: PluginContext) -> PluginResult:
    ref = date.fromisoformat(params.get("reference_date") or date.today().isoformat())
    mm_dd = ref.strftime("-%m-%d")
    with _db_connect(ctx) as conn:
        rows = conn.execute(
            "SELECT entry_date, entry FROM journal WHERE entry_date LIKE ? AND entry_date < ? ORDER BY entry_date DESC",
            (f"%{mm_dd}", ref.isoformat()),
        ).fetchall()
    if not rows:
        return PluginResult(True, f"No journal entries found for {ref.strftime('%B %d')} in past years.", "No past memories.", {"memories": []})
    memories = [dict(r) for r in rows]
    text = "; ".join(f"On {m['entry_date']}: {m['entry']}" for m in memories)
    return PluginResult(True, text, text, {"memories": memories})
