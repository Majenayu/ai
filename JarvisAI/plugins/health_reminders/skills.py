"""Section 1 skills for medicine, water, posture, and eye-care reminders."""

from datetime import date, datetime, timedelta
import sqlite3
from contextlib import contextmanager
import time
from typing import Any

from sunday.plugins import PluginContext, PluginResult, skill


@contextmanager
def _db_connect(ctx: PluginContext):
    path = ctx.profile_storage_path("health_reminders.db")
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path)
    conn.row_factory = sqlite3.Row
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS health_alerts (
            id TEXT PRIMARY KEY,
            kind TEXT NOT NULL,
            label TEXT NOT NULL,
            interval_seconds INTEGER NOT NULL,
            next_run REAL NOT NULL,
            active INTEGER NOT NULL DEFAULT 1,
            last_taken_date TEXT
        )
        """
    )
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS water_log (
            day TEXT PRIMARY KEY,
            cups INTEGER NOT NULL DEFAULT 0
        )
        """
    )
    conn.commit()
    try:
        yield conn
        conn.commit()
    finally:
        conn.close()


def _schedule_job(ctx: PluginContext, alert_id: str, run_at: float) -> None:
    try:
        ctx.schedule_background_job(alert_id, run_at, "fire_health_alert", {"alert_id": alert_id})
    except RuntimeError:
        pass


@skill(
    ability_id="0082",
    name="medicine_reminder",
    description="Reminds you to take medicines on time.",
    triggers=["list my medicine reminders"],
    parameters={
        "type": "object",
        "properties": {
            "action": {"type": "string", "enum": ["set", "taken", "list", "cancel"]},
            "medicine": {"type": "string", "minLength": 1, "maxLength": 120},
            "time_of_day": {"type": "string", "minLength": 4, "maxLength": 8},
            "dosage": {"type": "string", "minLength": 1, "maxLength": 60},
        },
        "required": ["action"],
        "additionalProperties": False,
    },
    permissions=["notifications", "files"],
)
def medicine_reminder(params: dict[str, Any], ctx: PluginContext) -> PluginResult:
    action = params["action"]
    with _db_connect(ctx) as conn:
        if action == "list":
            rows = [dict(r) for r in conn.execute("SELECT id, label, last_taken_date FROM health_alerts WHERE kind='medicine' AND active=1").fetchall()]
            if not rows:
                return PluginResult(True, "No active medicine reminders.", "No medicine reminders.", {"medicines": []})
            text = "; ".join(r["label"] for r in rows)
            return PluginResult(True, f"Medicine reminders: {text}.", text, {"medicines": rows})
        med = params.get("medicine", "").strip()
        if not med:
            return PluginResult(False, "Please specify the medicine name.", "Missing medicine name.")
        alert_id = f"med_{med.casefold().replace(' ', '_')}"
        if action == "set":
            t_str = params.get("time_of_day", "08:00").strip()
            hh, mm = map(int, t_str.split(":")[:2])
            now = datetime.now()
            target = now.replace(hour=hh, minute=mm, second=0, microsecond=0)
            if target <= now:
                target += timedelta(days=1)
            dosage = params.get("dosage", "").strip()
            label = f"{med} ({dosage}) at {t_str}" if dosage else f"{med} at {t_str}"
            conn.execute(
                "INSERT OR REPLACE INTO health_alerts (id, kind, label, interval_seconds, next_run, active) "
                "VALUES (?, 'medicine', ?, 86400, ?, 1)",
                (alert_id, label, target.timestamp()),
            )
            _schedule_job(ctx, alert_id, target.timestamp())
            return PluginResult(True, f"Medicine reminder set for {label}.", f"Set {label}.", {"alert_id": alert_id})
        if action == "taken":
            today_str = date.today().isoformat()
            cur = conn.execute("UPDATE health_alerts SET last_taken_date=? WHERE id=?", (today_str, alert_id))
            if cur.rowcount == 0:
                return PluginResult(False, f"No reminder found for {med}.", "Not found.")
            return PluginResult(True, f"Logged that you took {med} today.", f"Logged {med}.")
        cur = conn.execute("UPDATE health_alerts SET active=0 WHERE id=?", (alert_id,))
        ctx.cancel_background_job(alert_id)
        return PluginResult(cur.rowcount > 0, f"Cancelled medicine reminder for {med}.", "Cancelled.")


@skill(
    ability_id="0083",
    name="water_reminder",
    description="Reminds you to drink water.",
    triggers=["remind me to drink water every hour"],
    parameters={
        "type": "object",
        "properties": {
            "action": {"type": "string", "enum": ["start", "stop", "log", "status"]},
            "interval_minutes": {"type": "integer", "minimum": 10, "maximum": 360},
            "cups": {"type": "integer", "minimum": 1, "maximum": 20},
        },
        "required": ["action"],
        "additionalProperties": False,
    },
    permissions=["notifications", "files"],
)
def water_reminder(params: dict[str, Any], ctx: PluginContext) -> PluginResult:
    action = params["action"]
    today_str = date.today().isoformat()
    alert_id = "water_hourly"
    with _db_connect(ctx) as conn:
        if action == "start":
            mins = int(params.get("interval_minutes", 60))
            next_run = time.time() + mins * 60
            conn.execute(
                "INSERT OR REPLACE INTO health_alerts (id, kind, label, interval_seconds, next_run, active) "
                "VALUES (?, 'water', 'Time to drink a glass of water', ?, ?, 1)",
                (alert_id, mins * 60, next_run),
            )
            _schedule_job(ctx, alert_id, next_run)
            return PluginResult(True, f"Water reminder started every {mins} minutes.", f"Water every {mins}m.")
        if action == "stop":
            conn.execute("UPDATE health_alerts SET active=0 WHERE id=?", (alert_id,))
            ctx.cancel_background_job(alert_id)
            return PluginResult(True, "Stopped water reminders.", "Water reminder stopped.")
        row = conn.execute("SELECT cups FROM water_log WHERE day=?", (today_str,)).fetchone()
        cups = row["cups"] if row else 0
        if action == "log":
            cups += int(params.get("cups", 1))
            conn.execute("INSERT OR REPLACE INTO water_log (day, cups) VALUES (?, ?)", (today_str, cups))
            return PluginResult(True, f"Logged water intake. Today's total: {cups} cup(s).", f"{cups} cup(s) today.", {"cups": cups})
        return PluginResult(True, f"You have logged {cups} cup(s) of water today.", f"{cups} cup(s).", {"cups": cups})


def _toggle_interval_alert(ctx: PluginContext, alert_id: str, kind: str, label: str, action: str, interval_minutes: int) -> PluginResult:
    with _db_connect(ctx) as conn:
        if action == "start":
            next_run = time.time() + interval_minutes * 60
            conn.execute(
                "INSERT OR REPLACE INTO health_alerts (id, kind, label, interval_seconds, next_run, active) "
                "VALUES (?, ?, ?, ?, ?, 1)",
                (alert_id, kind, label, interval_minutes * 60, next_run),
            )
            _schedule_job(ctx, alert_id, next_run)
            return PluginResult(True, f"Started {kind} reminders every {interval_minutes} minutes.", f"{kind} every {interval_minutes}m.")
        conn.execute("UPDATE health_alerts SET active=0 WHERE id=?", (alert_id,))
    ctx.cancel_background_job(alert_id)
    return PluginResult(True, f"Stopped {kind} reminders.", f"{kind} stopped.")


@skill(
    ability_id="0084",
    name="posture_reminder",
    description="Reminds you to stretch and sit straight.",
    triggers=["start posture reminders"],
    parameters={
        "type": "object",
        "properties": {
            "action": {"type": "string", "enum": ["start", "stop"]},
            "interval_minutes": {"type": "integer", "minimum": 10, "maximum": 240},
        },
        "required": ["action"],
        "additionalProperties": False,
    },
    permissions=["notifications", "files"],
)
def posture_reminder(params: dict[str, Any], ctx: PluginContext) -> PluginResult:
    return _toggle_interval_alert(
        ctx,
        "posture_check",
        "posture",
        "Sit straight, drop your shoulders, and stretch for 30 seconds",
        params["action"],
        int(params.get("interval_minutes", 45)),
    )


@skill(
    ability_id="0085",
    name="eye_care_reminder",
    description="Reminds you to rest your eyes every 20 minutes.",
    triggers=["start eye care reminders"],
    parameters={
        "type": "object",
        "properties": {
            "action": {"type": "string", "enum": ["start", "stop"]},
            "interval_minutes": {"type": "integer", "minimum": 10, "maximum": 120},
        },
        "required": ["action"],
        "additionalProperties": False,
    },
    permissions=["notifications", "files"],
)
def eye_care_reminder(params: dict[str, Any], ctx: PluginContext) -> PluginResult:
    return _toggle_interval_alert(
        ctx,
        "eye_care_20_20_20",
        "eye care",
        "20-20-20 eye break: look 20 feet away for 20 seconds",
        params["action"],
        int(params.get("interval_minutes", 20)),
    )


@skill(
    ability_id="0082",
    name="fire_health_alert",
    description="Announces a scheduled health reminder and queues the next interval.",
    triggers=[],
    parameters={
        "type": "object",
        "properties": {"alert_id": {"type": "string", "minLength": 1, "maxLength": 64}},
        "required": ["alert_id"],
        "additionalProperties": False,
    },
    permissions=["notifications", "files"],
)
def fire_health_alert(params: dict[str, Any], ctx: PluginContext) -> PluginResult:
    alert_id = params["alert_id"]
    with _db_connect(ctx) as conn:
        row = conn.execute("SELECT * FROM health_alerts WHERE id=?", (alert_id,)).fetchone()
        if row is None or not row["active"]:
            return PluginResult(True, "", "Alert inactive.")
        next_run = time.time() + int(row["interval_seconds"])
        conn.execute("UPDATE health_alerts SET next_run=? WHERE id=?", (next_run, alert_id))
    _schedule_job(ctx, alert_id, next_run)
    ctx.speak(row["label"])
    ctx.notify_ui("notification", {"title": "Health Reminder", "message": row["label"], "id": alert_id})
    return PluginResult(True, row["label"], row["label"], {"alert_id": alert_id})
