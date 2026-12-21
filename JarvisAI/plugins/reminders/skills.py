"""Section 1 skills for reminders, alarms, timers, and stopwatch."""

from datetime import datetime, timedelta
import json
import sqlite3
from contextlib import contextmanager
import time
from typing import Any
import uuid

from sunday.core.windows_notify import show_windows_toast
from sunday.plugins import PluginContext, PluginResult, skill


@contextmanager
def _db_connect(ctx: PluginContext):
    db_path = ctx.profile_storage_path("reminders.db")
    db_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS reminders (
            id TEXT PRIMARY KEY,
            kind TEXT NOT NULL,
            message TEXT NOT NULL,
            run_at REAL,
            recurrence TEXT,
            place TEXT,
            place_event TEXT,
            metadata_json TEXT NOT NULL DEFAULT '{}',
            status TEXT NOT NULL DEFAULT 'active',
            created_at REAL NOT NULL
        )
        """
    )
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS stopwatches (
            label TEXT PRIMARY KEY,
            started_at REAL,
            accumulated REAL NOT NULL DEFAULT 0.0,
            running INTEGER NOT NULL DEFAULT 0,
            laps_json TEXT NOT NULL DEFAULT '[]'
        )
        """
    )
    conn.commit()
    try:
        yield conn
        conn.commit()
    finally:
        conn.close()


def _reminder_row_active(ctx: PluginContext, reminder_id: Any) -> bool:
    """Verify hook: the reminder the tool reported is stored and active."""
    if not reminder_id:
        return False
    with _db_connect(ctx) as conn:
        row = conn.execute(
            "SELECT status FROM reminders WHERE id = ?", (str(reminder_id),)
        ).fetchone()
    return row is not None and row["status"] == "active"


def _parse_datetime(raw: str) -> datetime:
    text = raw.strip()
    if len(text) == 5 and ":" in text:
        hh, mm = map(int, text.split(":"))
        now = datetime.now()
        target = now.replace(hour=hh, minute=mm, second=0, microsecond=0)
        if target <= now:
            target += timedelta(days=1)
        return target
    if len(text) == 10 and text[4] == "-" and text[7] == "-":
        return datetime.fromisoformat(text + "T09:00:00")
    return datetime.fromisoformat(text)


def _schedule_job(ctx: PluginContext, reminder_id: str, run_at: float) -> None:
    try:
        ctx.schedule_background_job(
            reminder_id, run_at, "fire_reminder", {"reminder_id": reminder_id}
        )
    except RuntimeError:
        pass


def _next_occurrence(run_at: float, interval: str) -> float:
    dt = datetime.fromtimestamp(run_at)
    if interval == "daily":
        return (dt + timedelta(days=1)).timestamp()
    if interval == "weekly":
        return (dt + timedelta(weeks=1)).timestamp()
    if interval == "monthly":
        month = dt.month + 1
        year = dt.year + (1 if month > 12 else 0)
        month = 1 if month > 12 else month
        day = min(dt.day, 28)
        return dt.replace(year=year, month=month, day=day).timestamp()
    return run_at


@skill(
    ability_id="0006",
    name="set_time_reminder",
    description="Reminds you at an exact time or after a number of seconds or minutes.",
    triggers=["remind me at 5 pm to call mom"],
    parameters={
        "type": "object",
        "properties": {
            "message": {"type": "string", "minLength": 1, "maxLength": 300},
            "at_iso": {"type": "string", "minLength": 1, "maxLength": 64},
            "in_minutes": {"type": "number", "minimum": 0.01, "maximum": 525600},
            "in_seconds": {"type": "number", "minimum": 1, "maximum": 86400},
            # Remind this many minutes before at_iso, e.g. 10 minutes before a meeting.
            "minutes_before": {"type": "number", "minimum": 0, "maximum": 10080},
        },
        "required": ["message"],
        "additionalProperties": False,
    },
    permissions=["notifications", "files"],
    verify=lambda params, ctx, result: _reminder_row_active(ctx, result.data.get("reminder_id")),
)
def set_time_reminder(params: dict[str, Any], ctx: PluginContext) -> PluginResult:
    message = params["message"].strip()
    in_seconds = params.get("in_seconds")
    if in_seconds is not None:
        secs = float(in_seconds)
        target_dt = datetime.now() + timedelta(seconds=secs)
        when_label = f"{int(secs) if secs.is_integer() else round(secs, 1)} second(s) ({target_dt.strftime('%H:%M:%S')})"
    elif "in_minutes" in params:
        target_dt = datetime.now() + timedelta(minutes=float(params["in_minutes"]))
        when_label = target_dt.strftime("%Y-%m-%d %H:%M")
    elif "at_iso" in params:
        target_dt = _parse_datetime(params["at_iso"])
        if params.get("minutes_before"):
            target_dt -= timedelta(minutes=float(params["minutes_before"]))
        when_label = target_dt.strftime("%Y-%m-%d %H:%M")
    else:
        return PluginResult(False, "Please provide a time or duration.", "Missing reminder time.")
    if params.get("minutes_before") and "at_iso" not in params:
        return PluginResult(False, "minutes_before needs an exact time (at_iso).", "minutes_before needs at_iso.")
    reminder_id = uuid.uuid4().hex[:12]
    run_at = target_dt.timestamp()
    with _db_connect(ctx) as conn:
        conn.execute(
            "INSERT INTO reminders (id, kind, message, run_at, created_at) VALUES (?, 'time', ?, ?, ?)",
            (reminder_id, message, run_at, time.time()),
        )
    _schedule_job(ctx, reminder_id, run_at)
    speech = f"Reminder set for {when_label}: {message}."
    return PluginResult(True, speech, speech, {"reminder_id": reminder_id, "run_at": run_at})


@skill(
    ability_id="0007",
    name="set_location_reminder",
    description="Reminds you when you arrive at or leave a place.",
    triggers=["remind me when I arrive at home to take the keys"],
    parameters={
        "type": "object",
        "properties": {
            "message": {"type": "string", "minLength": 1, "maxLength": 300},
            "place": {"type": "string", "minLength": 1, "maxLength": 120},
            "event": {"type": "string", "enum": ["arrive", "leave"]},
            "check_only": {"type": "boolean"},
        },
        "required": ["place"],
        "additionalProperties": False,
    },
    permissions=["notifications", "files", "location"],
)
def set_location_reminder(params: dict[str, Any], ctx: PluginContext) -> PluginResult:
    place = params["place"].strip()
    event = params.get("event", "arrive")
    if params.get("check_only"):
        with _db_connect(ctx) as conn:
            rows = conn.execute(
                "SELECT id, message FROM reminders WHERE kind='location' AND status='active' "
                "AND lower(place)=lower(?) AND place_event=?",
                (place, event),
            ).fetchall()
            if not rows:
                return PluginResult(True, f"No location reminders for {event} at {place}.", "None matched.")
            ids = [row["id"] for row in rows]
            messages = [row["message"] for row in rows]
            conn.executemany(
                "UPDATE reminders SET status='fired' WHERE id=?",
                [(item,) for item in ids],
            )
        joined = "; ".join(messages)
        return PluginResult(True, f"Location reminder for {place}: {joined}", joined, {"triggered": messages})
    message = params.get("message", "").strip()
    if not message:
        return PluginResult(False, "Please tell me what to remind you at that place.", "Missing message.")
    reminder_id = uuid.uuid4().hex[:12]
    with _db_connect(ctx) as conn:
        conn.execute(
            "INSERT INTO reminders (id, kind, message, place, place_event, created_at) "
            "VALUES (?, 'location', ?, ?, ?, ?)",
            (reminder_id, message, place, event, time.time()),
        )
    speech = f"Saved location reminder when you {event} at {place}: {message}."
    return PluginResult(True, speech, speech, {"reminder_id": reminder_id})


@skill(
    ability_id="0008",
    name="set_recurring_reminder",
    description="Repeats reminders daily, weekly, or monthly.",
    triggers=["remind me daily at 09:00 to review my schedule"],
    parameters={
        "type": "object",
        "properties": {
            "message": {"type": "string", "minLength": 1, "maxLength": 300},
            "interval": {"type": "string", "enum": ["daily", "weekly", "monthly"]},
            "time_of_day": {"type": "string", "minLength": 4, "maxLength": 8},
        },
        "required": ["message", "interval"],
        "additionalProperties": False,
    },
    permissions=["notifications", "files"],
)
def set_recurring_reminder(params: dict[str, Any], ctx: PluginContext) -> PluginResult:
    message = params["message"].strip()
    interval = params["interval"]
    time_of_day = params.get("time_of_day", "09:00")
    target_dt = _parse_datetime(time_of_day)
    reminder_id = uuid.uuid4().hex[:12]
    run_at = target_dt.timestamp()
    with _db_connect(ctx) as conn:
        conn.execute(
            "INSERT INTO reminders (id, kind, message, run_at, recurrence, created_at) "
            "VALUES (?, 'recurring', ?, ?, ?, ?)",
            (reminder_id, message, run_at, interval, time.time()),
        )
    _schedule_job(ctx, reminder_id, run_at)
    speech = f"Set {interval} reminder at {target_dt.strftime('%H:%M')}: {message}."
    return PluginResult(True, speech, speech, {"reminder_id": reminder_id, "interval": interval})


@skill(
    ability_id="0009",
    name="snooze_reminder",
    description="Snoozes a reminder by voice.",
    triggers=["snooze my reminder"],
    parameters={
        "type": "object",
        "properties": {
            "reminder_id": {"type": "string", "minLength": 1, "maxLength": 64},
            "minutes": {"type": "integer", "minimum": 1, "maximum": 1440},
        },
        "required": [],
        "additionalProperties": False,
    },
    permissions=["notifications", "files"],
)
def snooze_reminder(params: dict[str, Any], ctx: PluginContext) -> PluginResult:
    minutes = int(params.get("minutes", 10))
    reminder_id = params.get("reminder_id")
    new_run_at = time.time() + minutes * 60
    with _db_connect(ctx) as conn:
        if reminder_id:
            row = conn.execute("SELECT * FROM reminders WHERE id=?", (reminder_id,)).fetchone()
        else:
            row = conn.execute(
                "SELECT * FROM reminders WHERE kind IN ('time', 'recurring', 'alarm', 'pickup') "
                "ORDER BY created_at DESC LIMIT 1"
            ).fetchone()
        if row is None:
            return PluginResult(False, "I could not find a reminder to snooze.", "No reminder found.")
        reminder_id = row["id"]
        conn.execute(
            "UPDATE reminders SET run_at=?, status='active' WHERE id=?",
            (new_run_at, reminder_id),
        )
    ctx.cancel_background_job(reminder_id)
    _schedule_job(ctx, reminder_id, new_run_at)
    speech = f"Snoozed '{row['message']}' for {minutes} minutes."
    return PluginResult(True, speech, speech, {"reminder_id": reminder_id, "run_at": new_run_at})


@skill(
    ability_id="0010",
    name="manage_alarm",
    description="Sets, lists, and cancels alarms.",
    triggers=["list my alarms", "set an alarm for 07:00"],
    parameters={
        "type": "object",
        "properties": {
            "action": {"type": "string", "enum": ["set", "list", "cancel"]},
            "time_str": {"type": "string", "minLength": 1, "maxLength": 32},
            "label": {"type": "string", "minLength": 1, "maxLength": 120},
            "alarm_id": {"type": "string", "minLength": 1, "maxLength": 64},
        },
        "required": ["action"],
        "additionalProperties": False,
    },
    permissions=["notifications", "files"],
)
def manage_alarm(params: dict[str, Any], ctx: PluginContext) -> PluginResult:
    action = params.get("action", "list")
    if action == "set":
        if "time_str" not in params:
            return PluginResult(False, "Please specify the alarm time.", "Missing alarm time.")
        target_dt = _parse_datetime(params["time_str"])
        alarm_id = uuid.uuid4().hex[:12]
        label = params.get("label", "Alarm").strip()
        run_at = target_dt.timestamp()
        with _db_connect(ctx) as conn:
            conn.execute(
                "INSERT INTO reminders (id, kind, message, run_at, created_at) VALUES (?, 'alarm', ?, ?, ?)",
                (alarm_id, label, run_at, time.time()),
            )
        _schedule_job(ctx, alarm_id, run_at)
        speech = f"Alarm set for {target_dt.strftime('%H:%M')} ({label})."
        return PluginResult(True, speech, speech, {"alarm_id": alarm_id, "run_at": run_at})
    if action == "list":
        with _db_connect(ctx) as conn:
            rows = conn.execute(
                "SELECT id, message, run_at FROM reminders WHERE kind IN ('alarm', 'gentle_alarm') "
                "AND status='active' ORDER BY run_at ASC"
            ).fetchall()
        if not rows:
            return PluginResult(True, "You have no active alarms.", "No active alarms.", {"alarms": []})
        alarms = [
            {
                "id": r["id"],
                "label": r["message"],
                "time": datetime.fromtimestamp(r["run_at"]).strftime("%Y-%m-%d %H:%M"),
            }
            for r in rows
        ]
        summary = ", ".join(f"{a['time']} ({a['label']})" for a in alarms)
        return PluginResult(True, f"Active alarms: {summary}.", summary, {"alarms": alarms})
    alarm_id = params.get("alarm_id")
    label = params.get("label")
    with _db_connect(ctx) as conn:
        if alarm_id:
            row = conn.execute(
                "SELECT id, message FROM reminders WHERE id=? AND kind IN ('alarm', 'gentle_alarm')",
                (alarm_id,),
            ).fetchone()
        elif label:
            row = conn.execute(
                "SELECT id, message FROM reminders WHERE lower(message)=lower(?) "
                "AND kind IN ('alarm', 'gentle_alarm') AND status='active'",
                (label,),
            ).fetchone()
        else:
            row = conn.execute(
                "SELECT id, message FROM reminders WHERE kind IN ('alarm', 'gentle_alarm') "
                "AND status='active' ORDER BY created_at DESC LIMIT 1"
            ).fetchone()
        if row is None:
            return PluginResult(False, "No matching alarm found to cancel.", "No alarm found.")
        conn.execute("UPDATE reminders SET status='cancelled' WHERE id=?", (row["id"],))
    ctx.cancel_background_job(row["id"])
    return PluginResult(True, f"Cancelled alarm {row['message']}.", f"Cancelled {row['message']}.")


@skill(
    ability_id="0011",
    name="gentle_wake_alarm",
    description="Wakes you gradually with rising music or chimes.",
    triggers=["set a gentle wake alarm for 07:00"],
    parameters={
        "type": "object",
        "properties": {
            "time_str": {"type": "string", "minLength": 1, "maxLength": 32},
            "label": {"type": "string", "minLength": 1, "maxLength": 120},
            "fade_minutes": {"type": "integer", "minimum": 1, "maximum": 30},
        },
        "required": ["time_str"],
        "additionalProperties": False,
    },
    permissions=["notifications", "files"],
)
def gentle_wake_alarm(params: dict[str, Any], ctx: PluginContext) -> PluginResult:
    target_dt = _parse_datetime(params["time_str"])
    fade = int(params.get("fade_minutes", 5))
    label = params.get("label", "Gentle Wake").strip()
    alarm_id = uuid.uuid4().hex[:12]
    run_at = target_dt.timestamp()
    meta = json.dumps({"fade_minutes": fade})
    with _db_connect(ctx) as conn:
        conn.execute(
            "INSERT INTO reminders (id, kind, message, run_at, metadata_json, created_at) "
            "VALUES (?, 'gentle_alarm', ?, ?, ?, ?)",
            (alarm_id, label, run_at, meta, time.time()),
        )
    _schedule_job(ctx, alarm_id, run_at)
    speech = f"Gentle wake alarm set for {target_dt.strftime('%H:%M')} with a {fade}-minute fade-in."
    return PluginResult(True, speech, speech, {"alarm_id": alarm_id, "fade_minutes": fade})


@skill(
    ability_id="0012",
    name="manage_timer",
    description="Runs several named timers at once.",
    triggers=["list active timers", "start a 5 minute pasta timer"],
    parameters={
        "type": "object",
        "properties": {
            "action": {"type": "string", "enum": ["start", "list", "cancel"]},
            "name": {"type": "string", "minLength": 1, "maxLength": 80},
            "seconds": {"type": "number", "minimum": 1, "maximum": 86400},
        },
        "required": [],
        "additionalProperties": False,
    },
    permissions=["notifications", "files"],
)
def manage_timer(params: dict[str, Any], ctx: PluginContext) -> PluginResult:
    action = params.get("action", "list")
    name = params.get("name", "timer").strip()
    if action == "start":
        seconds = float(params.get("seconds", 0))
        if seconds <= 0:
            return PluginResult(False, "Please specify timer duration in seconds.", "Missing seconds.")
        timer_id = f"timer_{uuid.uuid4().hex[:10]}"
        run_at = time.time() + seconds
        with _db_connect(ctx) as conn:
            conn.execute(
                "INSERT INTO reminders (id, kind, message, run_at, created_at) VALUES (?, 'timer', ?, ?, ?)",
                (timer_id, name, run_at, time.time()),
            )
        _schedule_job(ctx, timer_id, run_at)
        speech = f"Started {name} timer for {int(seconds)} seconds."
        return PluginResult(True, speech, speech, {"timer_id": timer_id, "name": name, "seconds": seconds})
    if action == "list":
        now = time.time()
        with _db_connect(ctx) as conn:
            rows = conn.execute(
                "SELECT id, message, run_at FROM reminders WHERE kind='timer' AND status='active' ORDER BY run_at ASC"
            ).fetchall()
        active = [
            {"id": r["id"], "name": r["message"], "remaining_seconds": max(0, int(round(r["run_at"] - now)))}
            for r in rows
        ]
        if not active:
            return PluginResult(True, "No timers are currently running.", "No active timers.", {"timers": []})
        text = ", ".join(f"{t['name']}: {t['remaining_seconds']}s left" for t in active)
        return PluginResult(True, f"Active timers: {text}.", text, {"timers": active})
    with _db_connect(ctx) as conn:
        row = conn.execute(
            "SELECT id, message FROM reminders WHERE kind='timer' AND status='active' AND lower(message)=lower(?)",
            (name,),
        ).fetchone()
        if row is None:
            return PluginResult(False, f"No active timer named {name}.", "Timer not found.")
        conn.execute("UPDATE reminders SET status='cancelled' WHERE id=?", (row["id"],))
    ctx.cancel_background_job(row["id"])
    return PluginResult(True, f"Cancelled {row['message']} timer.", f"Cancelled {row['message']}.")


@skill(
    ability_id="0013",
    name="stopwatch_action",
    description="Runs a stopwatch with lap times.",
    triggers=["start stopwatch", "stopwatch lap"],
    parameters={
        "type": "object",
        "properties": {
            "action": {"type": "string", "enum": ["start", "lap", "stop", "status"]},
            "label": {"type": "string", "minLength": 1, "maxLength": 64},
        },
        "required": ["action"],
        "additionalProperties": False,
    },
    permissions=["files"],
)
def stopwatch_action(params: dict[str, Any], ctx: PluginContext) -> PluginResult:
    action = params.get("action", "status")
    label = params.get("label", "default").strip()
    now = time.time()
    with _db_connect(ctx) as conn:
        row = conn.execute("SELECT * FROM stopwatches WHERE label=?", (label,)).fetchone()
        if action == "start":
            conn.execute(
                "INSERT OR REPLACE INTO stopwatches (label, started_at, accumulated, running, laps_json) "
                "VALUES (?, ?, 0.0, 1, '[]')",
                (label, now),
            )
            return PluginResult(True, f"Stopwatch '{label}' started.", "Stopwatch running.", {"label": label})
        if row is None:
            return PluginResult(False, f"Stopwatch '{label}' has not been started.", "Not started.")
        elapsed = row["accumulated"] + ((now - row["started_at"]) if row["running"] and row["started_at"] else 0.0)
        laps = json.loads(row["laps_json"])
        if action == "lap":
            laps.append(round(elapsed, 2))
            conn.execute("UPDATE stopwatches SET laps_json=? WHERE label=?", (json.dumps(laps), label))
            speech = f"Lap {len(laps)} recorded at {elapsed:.2f} seconds."
            return PluginResult(True, speech, speech, {"elapsed": round(elapsed, 2), "laps": laps})
        if action == "stop":
            conn.execute(
                "UPDATE stopwatches SET accumulated=?, running=0, started_at=NULL WHERE label=?",
                (elapsed, label),
            )
            speech = f"Stopwatch stopped at {elapsed:.2f} seconds with {len(laps)} lap(s)."
            return PluginResult(True, speech, speech, {"elapsed": round(elapsed, 2), "laps": laps})
        speech = f"Stopwatch '{label}' is at {elapsed:.2f} seconds ({len(laps)} laps)."
        return PluginResult(True, speech, speech, {"elapsed": round(elapsed, 2), "laps": laps, "running": bool(row["running"])})


@skill(
    ability_id="0045",
    name="set_bill_reminder",
    description="Reminds you before bills are due.",
    triggers=["remind me about my electric bill due 2026-12-20"],
    parameters={
        "type": "object",
        "properties": {
            "bill_name": {"type": "string", "minLength": 1, "maxLength": 120},
            "due_date": {"type": "string", "minLength": 8, "maxLength": 32},
            "amount": {"type": "number", "minimum": 0, "maximum": 1000000},
            "lead_days": {"type": "integer", "minimum": 0, "maximum": 60},
        },
        "required": ["bill_name", "due_date"],
        "additionalProperties": False,
    },
    permissions=["notifications", "files"],
)
def set_bill_reminder(params: dict[str, Any], ctx: PluginContext) -> PluginResult:
    bill_name = params["bill_name"].strip()
    due_dt = _parse_datetime(params["due_date"])
    lead_days = int(params.get("lead_days", 2))
    amount = float(params.get("amount", 0.0))
    remind_dt = due_dt - timedelta(days=lead_days)
    reminder_id = uuid.uuid4().hex[:12]
    amount_text = f" (${amount:.2f})" if amount > 0 else ""
    message = f"Pay {bill_name}{amount_text} due {due_dt.strftime('%Y-%m-%d')}"
    with _db_connect(ctx) as conn:
        conn.execute(
            "INSERT INTO reminders (id, kind, message, run_at, metadata_json, created_at) "
            "VALUES (?, 'bill', ?, ?, ?, ?)",
            (reminder_id, message, remind_dt.timestamp(), json.dumps({"amount": amount, "due": due_dt.isoformat()}), time.time()),
        )
    _schedule_job(ctx, reminder_id, remind_dt.timestamp())
    speech = f"Bill reminder saved for {bill_name}; I'll remind you on {remind_dt.strftime('%Y-%m-%d')}."
    return PluginResult(True, speech, speech, {"reminder_id": reminder_id})


@skill(
    ability_id="0046",
    name="set_trial_guard",
    description="Reminds you to cancel free trials before you are charged.",
    triggers=["watch my streaming free trial ending 2026-12-25"],
    parameters={
        "type": "object",
        "properties": {
            "service_name": {"type": "string", "minLength": 1, "maxLength": 120},
            "end_date": {"type": "string", "minLength": 8, "maxLength": 32},
            "lead_days": {"type": "integer", "minimum": 0, "maximum": 30},
        },
        "required": ["service_name", "end_date"],
        "additionalProperties": False,
    },
    permissions=["notifications", "files"],
)
def set_trial_guard(params: dict[str, Any], ctx: PluginContext) -> PluginResult:
    service = params["service_name"].strip()
    end_dt = _parse_datetime(params["end_date"])
    lead_days = int(params.get("lead_days", 2))
    remind_dt = end_dt - timedelta(days=lead_days)
    reminder_id = uuid.uuid4().hex[:12]
    message = f"Cancel {service} free trial before {end_dt.strftime('%Y-%m-%d')}"
    with _db_connect(ctx) as conn:
        conn.execute(
            "INSERT INTO reminders (id, kind, message, run_at, created_at) VALUES (?, 'trial', ?, ?, ?)",
            (reminder_id, message, remind_dt.timestamp(), time.time()),
        )
    _schedule_job(ctx, reminder_id, remind_dt.timestamp())
    speech = f"Free Trial Guard set for {service}; reminder scheduled for {remind_dt.strftime('%Y-%m-%d')}."
    return PluginResult(True, speech, speech, {"reminder_id": reminder_id})


@skill(
    ability_id="0047",
    name="deadline_countdown",
    description="Counts down to important deadlines.",
    triggers=["check my deadlines"],
    parameters={
        "type": "object",
        "properties": {
            "action": {"type": "string", "enum": ["set", "check"]},
            "title": {"type": "string", "minLength": 1, "maxLength": 120},
            "target_date": {"type": "string", "minLength": 8, "maxLength": 32},
        },
        "required": [],
        "additionalProperties": False,
    },
    permissions=["notifications", "files"],
)
def deadline_countdown(params: dict[str, Any], ctx: PluginContext) -> PluginResult:
    action = params.get("action", "set" if "title" in params and "target_date" in params else "check")
    if action == "set":
        title = params.get("title", "").strip()
        target_raw = params.get("target_date", "").strip()
        if not title or not target_raw:
            return PluginResult(False, "Please provide both a deadline title and date.", "Missing fields.")
        target_dt = _parse_datetime(target_raw)
        reminder_id = uuid.uuid4().hex[:12]
        with _db_connect(ctx) as conn:
            conn.execute(
                "INSERT INTO reminders (id, kind, message, run_at, created_at) VALUES (?, 'deadline', ?, ?, ?)",
                (reminder_id, title, target_dt.timestamp(), time.time()),
            )
        days = max(0, (target_dt.date() - datetime.now().date()).days)
        speech = f"Deadline '{title}' saved: {days} day(s) remaining until {target_dt.strftime('%Y-%m-%d')}."
        return PluginResult(True, speech, speech, {"reminder_id": reminder_id, "days_left": days})
    with _db_connect(ctx) as conn:
        rows = conn.execute(
            "SELECT message, run_at FROM reminders WHERE kind='deadline' AND status='active' ORDER BY run_at ASC"
        ).fetchall()
    if not rows:
        return PluginResult(True, "You have no active deadlines.", "No deadlines.", {"deadlines": []})
    today = datetime.now().date()
    items = []
    for r in rows:
        dt = datetime.fromtimestamp(r["run_at"]).date()
        items.append({"title": r["message"], "date": dt.isoformat(), "days_left": (dt - today).days})
    text = "; ".join(f"{i['title']} in {i['days_left']} day(s)" for i in items)
    return PluginResult(True, f"Deadlines: {text}.", text, {"deadlines": items})


@skill(
    ability_id="0081",
    name="set_pickup_reminder",
    description="Reminds you to collect kids, parcels, or laundry.",
    triggers=["remind me to pick up the parcel at 4 pm"],
    parameters={
        "type": "object",
        "properties": {
            "item": {"type": "string", "minLength": 1, "maxLength": 200},
            "at_iso": {"type": "string", "minLength": 1, "maxLength": 64},
            "place": {"type": "string", "minLength": 1, "maxLength": 120},
        },
        "required": ["item", "at_iso"],
        "additionalProperties": False,
    },
    permissions=["notifications", "files"],
)
def set_pickup_reminder(params: dict[str, Any], ctx: PluginContext) -> PluginResult:
    item = params["item"].strip()
    place = params.get("place", "").strip()
    target_dt = _parse_datetime(params["at_iso"])
    reminder_id = uuid.uuid4().hex[:12]
    message = f"Pick up {item}" + (f" from {place}" if place else "")
    with _db_connect(ctx) as conn:
        conn.execute(
            "INSERT INTO reminders (id, kind, message, run_at, place, created_at) VALUES (?, 'pickup', ?, ?, ?, ?)",
            (reminder_id, message, target_dt.timestamp(), place or None, time.time()),
        )
    _schedule_job(ctx, reminder_id, target_dt.timestamp())
    speech = f"Pickup reminder set for {target_dt.strftime('%Y-%m-%d %H:%M')}: {message}."
    return PluginResult(True, speech, speech, {"reminder_id": reminder_id})


@skill(
    ability_id="0006",
    name="fire_reminder",
    description="Announces a scheduled reminder, alarm, or timer when due.",
    triggers=[],
    parameters={
        "type": "object",
        "properties": {"reminder_id": {"type": "string", "minLength": 1, "maxLength": 64}},
        "required": ["reminder_id"],
        "additionalProperties": False,
    },
    permissions=["notifications", "files"],
)
def fire_reminder(params: dict[str, Any], ctx: PluginContext) -> PluginResult:
    reminder_id = params["reminder_id"]
    with _db_connect(ctx) as conn:
        row = conn.execute("SELECT * FROM reminders WHERE id=?", (reminder_id,)).fetchone()
        if row is None or row["status"] != "active":
            return PluginResult(True, "", "Reminder already handled.")
        recurrence = row["recurrence"]
        if recurrence in {"daily", "weekly", "monthly"}:
            next_at = _next_occurrence(row["run_at"] or time.time(), recurrence)
            conn.execute("UPDATE reminders SET run_at=? WHERE id=?", (next_at, reminder_id))
            _schedule_job(ctx, reminder_id, next_at)
        else:
            conn.execute("UPDATE reminders SET status='fired' WHERE id=?", (reminder_id,))
    kind_title = {
        "timer": "Timer Finished",
        "alarm": "Alarm",
        "gentle_alarm": "Gentle Wake Alarm",
        "bill": "Bill Reminder",
        "trial": "Free Trial Alert",
        "pickup": "Pickup Reminder",
    }.get(row["kind"], "Reminder")
    label = f"{row['kind'].replace('_', ' ').title()}: {row['message']}"
    show_windows_toast(
        kind_title,
        row["message"],
        play_sound=True,
        rising=(row["kind"] == "gentle_alarm"),
    )
    ctx.speak(label)
    ctx.notify_ui(
        "notification",
        {"title": kind_title, "message": label, "id": reminder_id, "kind": row["kind"]},
    )
    return PluginResult(True, label, label, {"reminder_id": reminder_id})
