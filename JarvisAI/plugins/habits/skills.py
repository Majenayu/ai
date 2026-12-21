"""Section 1 skills for goals, habit streaks, Pomodoro sessions, and sleep coaching."""

from datetime import date, datetime, timedelta
import sqlite3
from contextlib import contextmanager
import time
from typing import Any

from sunday.plugins import PluginContext, PluginResult, skill


@contextmanager
def _db_connect(ctx: PluginContext):
    path = ctx.profile_storage_path("habits.db")
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path)
    conn.row_factory = sqlite3.Row
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS goals (
            title_key TEXT PRIMARY KEY,
            title TEXT NOT NULL,
            target_date TEXT,
            percent INTEGER NOT NULL DEFAULT 0,
            updated_at REAL NOT NULL
        )
        """
    )
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS habits (
            name_key TEXT PRIMARY KEY,
            name TEXT NOT NULL,
            streak INTEGER NOT NULL DEFAULT 0,
            last_checkin TEXT
        )
        """
    )
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS pomodoro (
            id TEXT PRIMARY KEY,
            task TEXT NOT NULL,
            phase TEXT NOT NULL,
            work_minutes INTEGER NOT NULL,
            break_minutes INTEGER NOT NULL,
            ends_at REAL NOT NULL,
            active INTEGER NOT NULL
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
    ability_id="0029",
    name="manage_goals",
    description="Tracks long-term goals and progress.",
    triggers=["check my goals"],
    parameters={
        "type": "object",
        "properties": {
            "action": {"type": "string", "enum": ["add", "progress", "list"]},
            "title": {"type": "string", "minLength": 1, "maxLength": 160},
            "target_date": {"type": "string", "minLength": 8, "maxLength": 32},
            "percent": {"type": "integer", "minimum": 0, "maximum": 100},
        },
        "required": ["action"],
        "additionalProperties": False,
    },
    permissions=["files"],
)
def manage_goals(params: dict[str, Any], ctx: PluginContext) -> PluginResult:
    action = params["action"]
    with _db_connect(ctx) as conn:
        if action == "list":
            rows = conn.execute("SELECT title, target_date, percent FROM goals ORDER BY updated_at DESC").fetchall()
            if not rows:
                return PluginResult(True, "No goals set yet.", "No goals.", {"goals": []})
            goals = [dict(r) for r in rows]
            text = "; ".join(f"{g['title']} ({g['percent']}%)" for g in goals)
            return PluginResult(True, f"Goals: {text}.", text, {"goals": goals})
        title = params.get("title", "").strip()
        if not title:
            return PluginResult(False, "Please specify a goal title.", "Missing goal title.")
        key = title.casefold()
        if action == "add":
            conn.execute(
                "INSERT OR REPLACE INTO goals (title_key, title, target_date, percent, updated_at) VALUES (?, ?, ?, ?, ?)",
                (key, title, params.get("target_date"), int(params.get("percent", 0)), time.time()),
            )
            return PluginResult(True, f"Added goal '{title}'.", f"Goal added: {title}.")
        pct = int(params.get("percent", 10))
        cur = conn.execute("UPDATE goals SET percent=?, updated_at=? WHERE title_key=?", (pct, time.time(), key))
        if cur.rowcount == 0:
            return PluginResult(False, f"Goal '{title}' not found.", "Goal not found.")
        return PluginResult(True, f"Updated '{title}' to {pct}% complete.", f"{title}: {pct}%.")


@skill(
    ability_id="0030",
    name="track_habit",
    description="Tracks daily habits with streaks.",
    triggers=["check my habit streaks"],
    parameters={
        "type": "object",
        "properties": {
            "action": {"type": "string", "enum": ["add", "checkin", "list"]},
            "name": {"type": "string", "minLength": 1, "maxLength": 120},
            "checkin_date": {"type": "string", "minLength": 10, "maxLength": 10},
        },
        "required": ["action"],
        "additionalProperties": False,
    },
    permissions=["files"],
)
def track_habit(params: dict[str, Any], ctx: PluginContext) -> PluginResult:
    action = params["action"]
    with _db_connect(ctx) as conn:
        if action == "list":
            rows = conn.execute("SELECT name, streak, last_checkin FROM habits ORDER BY streak DESC").fetchall()
            if not rows:
                return PluginResult(True, "No habits tracked yet.", "No habits.", {"habits": []})
            habits = [dict(r) for r in rows]
            text = "; ".join(f"{h['name']}: {h['streak']} day streak" for h in habits)
            return PluginResult(True, text, text, {"habits": habits})
        name = params.get("name", "").strip()
        if not name:
            return PluginResult(False, "Please specify the habit name.", "Missing habit name.")
        key = name.casefold()
        if action == "add":
            conn.execute("INSERT OR IGNORE INTO habits (name_key, name, streak) VALUES (?, ?, 0)", (key, name))
            return PluginResult(True, f"Habit '{name}' is now tracked.", f"Tracking {name}.")
        day_str = params.get("checkin_date") or date.today().isoformat()
        day_obj = date.fromisoformat(day_str)
        row = conn.execute("SELECT * FROM habits WHERE name_key=?", (key,)).fetchone()
        if row is None:
            streak = 1
            conn.execute("INSERT INTO habits (name_key, name, streak, last_checkin) VALUES (?, ?, ?, ?)", (key, name, streak, day_str))
        else:
            last = date.fromisoformat(row["last_checkin"]) if row["last_checkin"] else None
            if last == day_obj:
                streak = row["streak"]
            elif last == day_obj - timedelta(days=1):
                streak = row["streak"] + 1
            else:
                streak = 1
            conn.execute("UPDATE habits SET streak=?, last_checkin=? WHERE name_key=?", (streak, day_str, key))
        speech = f"Checked in '{name}'. Current streak: {streak} day(s)."
        return PluginResult(True, speech, speech, {"name": name, "streak": streak})


@skill(
    ability_id="0031",
    name="pomodoro_timer",
    description="Runs pomodoro sessions with breaks.",
    triggers=["start a pomodoro session"],
    parameters={
        "type": "object",
        "properties": {
            "action": {"type": "string", "enum": ["start", "stop", "status", "phase_done"]},
            "work_minutes": {"type": "integer", "minimum": 1, "maximum": 90},
            "break_minutes": {"type": "integer", "minimum": 1, "maximum": 30},
            "task": {"type": "string", "minLength": 1, "maxLength": 120},
            "phase": {"type": "string", "enum": ["work", "break"]},
        },
        "required": ["action"],
        "additionalProperties": False,
    },
    permissions=["notifications", "files"],
)
def pomodoro_timer(params: dict[str, Any], ctx: PluginContext) -> PluginResult:
    action = params["action"]
    job_id = "pomodoro_current"
    with _db_connect(ctx) as conn:
        row = conn.execute("SELECT * FROM pomodoro WHERE id='current'").fetchone()
        if action == "start":
            work = int(params.get("work_minutes", 25))
            brk = int(params.get("break_minutes", 5))
            task = params.get("task", "Focus session").strip()
            ends_at = time.time() + work * 60
            conn.execute(
                "INSERT OR REPLACE INTO pomodoro (id, task, phase, work_minutes, break_minutes, ends_at, active) "
                "VALUES ('current', ?, 'work', ?, ?, ?, 1)",
                (task, work, brk, ends_at),
            )
            try:
                ctx.schedule_background_job(job_id, ends_at, "pomodoro_timer", {"action": "phase_done", "phase": "work"})
            except RuntimeError:
                pass
            speech = f"Started {work}-minute Pomodoro for {task}, followed by a {brk}-minute break."
            return PluginResult(True, speech, speech, {"phase": "work", "work_minutes": work, "break_minutes": brk})
        if action == "stop":
            conn.execute("UPDATE pomodoro SET active=0 WHERE id='current'")
            ctx.cancel_background_job(job_id)
            return PluginResult(True, "Pomodoro session stopped.", "Pomodoro stopped.")
        if action == "phase_done":
            if row is None or not row["active"]:
                return PluginResult(True, "", "Pomodoro inactive.")
            if row["phase"] == "work":
                ends_at = time.time() + row["break_minutes"] * 60
                conn.execute("UPDATE pomodoro SET phase='break', ends_at=? WHERE id='current'", (ends_at,))
                try:
                    ctx.schedule_background_job(job_id, ends_at, "pomodoro_timer", {"action": "phase_done", "phase": "break"})
                except RuntimeError:
                    pass
                msg = f"Work block complete for {row['task']}. Take a {row['break_minutes']}-minute break."
            else:
                conn.execute("UPDATE pomodoro SET active=0 WHERE id='current'")
                msg = f"Break complete for {row['task']}. Ready for your next Pomodoro."
            ctx.speak(msg)
            ctx.notify_ui("notification", {"title": "Pomodoro", "message": msg})
            return PluginResult(True, msg, msg)
        if row is None or not row["active"]:
            return PluginResult(True, "No Pomodoro session is currently active.", "No active Pomodoro.", {"active": False})
        remaining = max(0, int(round((row["ends_at"] - time.time()) / 60)))
        speech = f"Pomodoro ({row['phase']}) for '{row['task']}': about {remaining} minute(s) remaining."
        return PluginResult(True, speech, speech, {"active": True, "phase": row["phase"], "remaining_minutes": remaining})


@skill(
    ability_id="0086",
    name="sleep_coach",
    description="Suggests a bedtime from your wake-up time.",
    triggers=["when should I sleep if I wake up at 06:30"],
    parameters={
        "type": "object",
        "properties": {
            "wake_time": {"type": "string", "minLength": 4, "maxLength": 8},
            "fall_asleep_minutes": {"type": "integer", "minimum": 0, "maximum": 60},
        },
        "required": ["wake_time"],
        "additionalProperties": False,
    },
    permissions=["files"],
)
def sleep_coach(params: dict[str, Any], ctx: PluginContext) -> PluginResult:
    wake_str = params["wake_time"].strip()
    hh, mm = map(int, wake_str.split(":")[:2])
    buffer_min = int(params.get("fall_asleep_minutes", 15))
    wake_dt = datetime.combine(date.today(), datetime.min.time()).replace(hour=hh, minute=mm)
    options = []
    for cycles in (6, 5, 4):
        bed_dt = wake_dt - timedelta(minutes=cycles * 90 + buffer_min)
        options.append({"cycles": cycles, "hours": cycles * 1.5, "bedtime": bed_dt.strftime("%H:%M")})
    text = ", ".join(f"{opt['bedtime']} ({opt['hours']}h)" for opt in options)
    speech = f"For a {wake_dt.strftime('%H:%M')} wake-up (including {buffer_min} min to fall asleep), try going to bed at {text}."
    return PluginResult(True, speech, speech, {"bedtimes": options})
