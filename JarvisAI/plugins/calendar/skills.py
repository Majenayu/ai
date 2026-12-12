"""Section 1 calendar skills: Google Calendar primary with local SQLite cache."""

from datetime import datetime, timedelta
import json
import os
from pathlib import Path
import re
import sqlite3
import tempfile
import time
from typing import Any
import uuid

from sunday.plugins import PluginContext, PluginResult, skill


CALENDAR_SCOPES = ["https://www.googleapis.com/auth/calendar"]
_BASE_DIR = Path(__file__).resolve().parents[2]
CREDENTIALS_PATH = _BASE_DIR / "credentials.json"
TOKEN_PATH = _BASE_DIR / "token.calendar.json"


def _db_connect(ctx: PluginContext, shared: bool = False) -> sqlite3.Connection:
    path = ctx.storage_path("family_calendar.db") if shared else ctx.profile_storage_path("calendar_cache.db")
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path)
    conn.row_factory = sqlite3.Row
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS events (
            id TEXT PRIMARY KEY,
            remote_id TEXT,
            title TEXT NOT NULL,
            start_iso TEXT NOT NULL,
            end_iso TEXT NOT NULL,
            attendees_json TEXT NOT NULL DEFAULT '[]',
            description TEXT NOT NULL DEFAULT '',
            member TEXT NOT NULL DEFAULT '',
            synced INTEGER NOT NULL DEFAULT 0,
            updated_at REAL NOT NULL
        )
        """
    )
    conn.commit()
    return conn


def _google_calendar_service():
    """Return an authorized Google Calendar v3 client when OAuth is configured, else None."""
    if not CREDENTIALS_PATH.is_file() and not TOKEN_PATH.is_file():
        return None
    try:
        from google.auth.transport.requests import Request
        from google.oauth2.credentials import Credentials
        from google_auth_oauthlib.flow import InstalledAppFlow
        from googleapiclient.discovery import build
    except ImportError:
        return None

    creds = None
    if TOKEN_PATH.is_file():
        creds = Credentials.from_authorized_user_file(str(TOKEN_PATH), CALENDAR_SCOPES)
    if creds and creds.expired and creds.refresh_token:
        creds.refresh(Request())
    if not creds or not creds.valid:
        if not CREDENTIALS_PATH.is_file():
            return None
        flow = InstalledAppFlow.from_client_secrets_file(str(CREDENTIALS_PATH), CALENDAR_SCOPES)
        creds = flow.run_local_server(port=0)

    tmp = None
    try:
        with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=str(TOKEN_PATH.parent), delete=False) as fh:
            tmp = fh.name
            fh.write(creds.to_json())
        os.replace(tmp, TOKEN_PATH)
    finally:
        if tmp and os.path.exists(tmp):
            os.remove(tmp)
    return build("calendar", "v3", credentials=creds, cache_discovery=False)


def _calendar_id(ctx: PluginContext) -> str:
    return str(ctx.get_setting("calendar_id") or os.environ.get("GOOGLE_CALENDAR_ID") or "primary").strip() or "primary"


def _parse_dt(value: str) -> datetime:
    cleaned = value.strip()
    if cleaned.endswith("Z"):
        cleaned = cleaned[:-1]
    return datetime.fromisoformat(cleaned)


def _format_google_dt(dt: datetime) -> str:
    return dt.isoformat() if dt.tzinfo else dt.strftime("%Y-%m-%dT%H:%M:%S")


def _find_clashes(events: list[dict[str, Any]]) -> list[tuple[dict[str, Any], dict[str, Any]]]:
    ordered = sorted(events, key=lambda e: e["start_iso"])
    clashes = []
    for idx, left in enumerate(ordered):
        left_end = _parse_dt(left["end_iso"])
        for right in ordered[idx + 1:]:
            right_start = _parse_dt(right["start_iso"])
            if right_start < left_end:
                clashes.append((left, right))
            else:
                break
    return clashes


@skill(
    ability_id="0002",
    name="create_calendar_event",
    description="Creates calendar events from a single spoken sentence.",
    triggers=["schedule team sync tomorrow at 10 am"],
    parameters={
        "type": "object",
        "properties": {
            "title": {"type": "string", "minLength": 1, "maxLength": 200},
            "start_iso": {"type": "string", "minLength": 10, "maxLength": 64},
            "end_iso": {"type": "string", "minLength": 10, "maxLength": 64},
            "duration_minutes": {"type": "integer", "minimum": 5, "maximum": 1440},
            "attendees": {"type": "array", "items": {"type": "string", "minLength": 3, "maxLength": 200}, "maxItems": 20},
            "description": {"type": "string", "minLength": 0, "maxLength": 2000},
        },
        "required": ["title", "start_iso"],
        "additionalProperties": False,
    },
    permissions=["calendar", "files", "network"],
)
def create_calendar_event(params: dict[str, Any], ctx: PluginContext) -> PluginResult:
    title = params["title"].strip()
    start_dt = _parse_dt(params["start_iso"])
    end_dt = _parse_dt(params["end_iso"]) if params.get("end_iso") else start_dt + timedelta(minutes=int(params.get("duration_minutes", 60)))
    if end_dt <= start_dt:
        return PluginResult(False, "Event end time must be after start time.", "Invalid event time range.")
    attendees = [item.strip() for item in params.get("attendees", []) if item.strip()]
    description = params.get("description", "").strip()
    event_id = uuid.uuid4().hex[:12]
    remote_id = None
    synced = 0

    service = _google_calendar_service()
    if service is not None:
        body = {
            "summary": title,
            "description": description,
            "start": {"dateTime": _format_google_dt(start_dt)},
            "end": {"dateTime": _format_google_dt(end_dt)},
        }
        if attendees:
            body["attendees"] = [{"email": addr} for addr in attendees]
        created = service.events().insert(calendarId=_calendar_id(ctx), body=body).execute()
        remote_id = created.get("id")
        if remote_id:
            event_id = remote_id
        synced = 1

    with _db_connect(ctx) as conn:
        conn.execute(
            "INSERT OR REPLACE INTO events (id, remote_id, title, start_iso, end_iso, attendees_json, description, synced, updated_at) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (event_id, remote_id, title, start_dt.isoformat(), end_dt.isoformat(), json.dumps(attendees), description, synced, time.time()),
        )
        day_prefix = start_dt.date().isoformat()
        day_events = [dict(r) for r in conn.execute("SELECT * FROM events WHERE start_iso LIKE ?", (f"{day_prefix}%",)).fetchall()]

    clashes = [pair for pair in _find_clashes(day_events) if event_id in {pair[0]["id"], pair[1]["id"]}]
    sync_note = "Synced with Google Calendar." if synced else "Saved to local SQLite calendar cache."
    clash_note = f" Warning: overlaps with {clashes[0][1]['title'] if clashes[0][0]['id'] == event_id else clashes[0][0]['title']}." if clashes else ""
    speech = f"Scheduled '{title}' on {start_dt.strftime('%Y-%m-%d %H:%M')}. {sync_note}{clash_note}"
    return PluginResult(True, speech, speech, {"event_id": event_id, "synced": bool(synced), "clashes": len(clashes)})


@skill(
    ability_id="0003",
    name="reschedule_meeting",
    description="Moves a meeting and tells everyone affected.",
    triggers=["reschedule my meeting"],
    parameters={
        "type": "object",
        "properties": {
            "event_id": {"type": "string", "minLength": 1, "maxLength": 128},
            "new_start_iso": {"type": "string", "minLength": 10, "maxLength": 64},
            "new_end_iso": {"type": "string", "minLength": 10, "maxLength": 64},
            "notify_attendees": {"type": "boolean"},
        },
        "required": ["event_id", "new_start_iso"],
        "additionalProperties": False,
    },
    permissions=["calendar", "files", "network"],
    risk="confirm",
)
def reschedule_meeting(params: dict[str, Any], ctx: PluginContext) -> PluginResult:
    event_id = params["event_id"].strip()
    new_start = _parse_dt(params["new_start_iso"])
    notify = bool(params.get("notify_attendees", True))
    with _db_connect(ctx) as conn:
        row = conn.execute("SELECT * FROM events WHERE id=? OR remote_id=?", (event_id, event_id)).fetchone()
        if row is None:
            return PluginResult(False, f"No calendar event found with ID {event_id}.", "Event not found.")
        old_duration = _parse_dt(row["end_iso"]) - _parse_dt(row["start_iso"])
        new_end = _parse_dt(params["new_end_iso"]) if params.get("new_end_iso") else (new_start + old_duration)
        service = _google_calendar_service()
        synced = 0
        if service is not None:
            target_id = row["remote_id"] or row["id"]
            service.events().patch(
                calendarId=_calendar_id(ctx),
                eventId=target_id,
                sendUpdates="all" if notify else "none",
                body={
                    "start": {"dateTime": _format_google_dt(new_start)},
                    "end": {"dateTime": _format_google_dt(new_end)},
                },
            ).execute()
            synced = 1
        conn.execute(
            "UPDATE events SET start_iso=?, end_iso=?, synced=?, updated_at=? WHERE id=?",
            (new_start.isoformat(), new_end.isoformat(), synced or row["synced"], time.time(), row["id"]),
        )
    attendees = json.loads(row["attendees_json"])
    notify_note = f" Notified {len(attendees)} attendee(s)." if notify and attendees else ""
    speech = f"Rescheduled '{row['title']}' to {new_start.strftime('%Y-%m-%d %H:%M')}.{notify_note}"
    return PluginResult(True, speech, speech, {"event_id": row["id"], "new_start": new_start.isoformat(), "synced": bool(synced)})


@skill(
    ability_id="0004",
    name="detect_calendar_clashes",
    description="Warns when two events overlap on your calendar.",
    triggers=["check my calendar for clashes"],
    parameters={
        "type": "object",
        "properties": {"date_str": {"type": "string", "minLength": 10, "maxLength": 10}},
        "required": [],
        "additionalProperties": False,
    },
    permissions=["calendar", "files"],
)
def detect_calendar_clashes(params: dict[str, Any], ctx: PluginContext) -> PluginResult:
    date_str = params.get("date_str")
    with _db_connect(ctx) as conn:
        if date_str:
            rows = conn.execute("SELECT * FROM events WHERE start_iso LIKE ?", (f"{date_str}%",)).fetchall()
        else:
            rows = conn.execute("SELECT * FROM events").fetchall()
    events = [dict(r) for r in rows]
    clashes = _find_clashes(events)
    if not clashes:
        return PluginResult(True, "No overlapping events found on your calendar.", "No clashes.", {"clashes": []})
    pairs = [{"first": a["title"], "second": b["title"], "at": b["start_iso"]} for a, b in clashes]
    summary = "; ".join(f"{p['first']} overlaps with {p['second']}" for p in pairs)
    return PluginResult(True, f"Calendar clash detected: {summary}.", summary, {"clashes": pairs})


@skill(
    ability_id="0005",
    name="find_free_slot",
    description="Finds a free slot that suits all attendees.",
    triggers=["find a free 30 minute slot today"],
    parameters={
        "type": "object",
        "properties": {
            "date_str": {"type": "string", "minLength": 10, "maxLength": 10},
            "duration_minutes": {"type": "integer", "minimum": 10, "maximum": 480},
            "attendees": {"type": "array", "items": {"type": "string", "minLength": 3, "maxLength": 200}, "maxItems": 20},
            "work_start": {"type": "string", "minLength": 5, "maxLength": 5},
            "work_end": {"type": "string", "minLength": 5, "maxLength": 5},
        },
        "required": ["date_str"],
        "additionalProperties": False,
    },
    permissions=["calendar", "files", "network"],
)
def find_free_slot(params: dict[str, Any], ctx: PluginContext) -> PluginResult:
    date_str = params["date_str"]
    duration = timedelta(minutes=int(params.get("duration_minutes", 30)))
    day_start = _parse_dt(f"{date_str}T{params.get('work_start', '09:00')}:00")
    day_end = _parse_dt(f"{date_str}T{params.get('work_end', '18:00')}:00")

    busy: list[tuple[datetime, datetime]] = []
    with _db_connect(ctx) as conn:
        rows = conn.execute("SELECT start_iso, end_iso FROM events WHERE start_iso LIKE ?", (f"{date_str}%",)).fetchall()
        for r in rows:
            busy.append((_parse_dt(r["start_iso"]), _parse_dt(r["end_iso"])))

    service = _google_calendar_service()
    attendees = [a.strip() for a in params.get("attendees", []) if a.strip()]
    if service is not None:
        items = [{"id": _calendar_id(ctx)}] + [{"id": email} for email in attendees]
        fb = service.freebusy().query(body={
            "timeMin": day_start.isoformat() + "Z",
            "timeMax": day_end.isoformat() + "Z",
            "items": items,
        }).execute()
        for cal_data in fb.get("calendars", {}).values():
            for interval in cal_data.get("busy", []):
                busy.append((_parse_dt(interval["start"]), _parse_dt(interval["end"])))

    busy.sort(key=lambda pair: pair[0])
    cursor = day_start
    for b_start, b_end in busy:
        if b_start >= cursor + duration:
            slot_end = cursor + duration
            speech = f"Free slot on {date_str}: {cursor.strftime('%H:%M')} to {slot_end.strftime('%H:%M')}."
            return PluginResult(True, speech, speech, {"start_iso": cursor.isoformat(), "end_iso": slot_end.isoformat()})
        if b_end > cursor:
            cursor = b_end
    if cursor + duration <= day_end:
        slot_end = cursor + duration
        speech = f"Free slot on {date_str}: {cursor.strftime('%H:%M')} to {slot_end.strftime('%H:%M')}."
        return PluginResult(True, speech, speech, {"start_iso": cursor.isoformat(), "end_iso": slot_end.isoformat()})
    return PluginResult(False, f"No free {int(duration.total_seconds() // 60)}-minute slot found on {date_str}.", "No free slot.")


def _parse_ics_dt(raw: str) -> datetime:
    digits = re.sub(r"[^0-9T]", "", raw.strip())
    if "T" in digits:
        return datetime.strptime(digits[:15], "%Y%m%dT%H%M%S")
    return datetime.strptime(digits[:8], "%Y%m%d").replace(hour=9, minute=0)


@skill(
    ability_id="0080",
    name="import_calendar_ics",
    description="Adds events from emails and tickets to your calendar.",
    triggers=["import calendar invite"],
    parameters={
        "type": "object",
        "properties": {"ics_text": {"type": "string", "minLength": 1, "maxLength": 50000}},
        "required": ["ics_text"],
        "additionalProperties": False,
    },
    permissions=["calendar", "files"],
)
def import_calendar_ics(params: dict[str, Any], ctx: PluginContext) -> PluginResult:
    # Untrusted ICS payload: extract strictly data fields (SUMMARY, DTSTART, DTEND); never execute commands.
    blocks = re.findall(r"BEGIN:VEVENT(.*?)END:VEVENT", params["ics_text"], flags=re.DOTALL | re.IGNORECASE)
    if not blocks:
        return PluginResult(False, "No valid calendar events found in the ICS data.", "No VEVENT blocks.")
    imported = []
    with _db_connect(ctx) as conn:
        for block in blocks:
            summary_m = re.search(r"^SUMMARY[^:]*:(.+)$", block, flags=re.MULTILINE | re.IGNORECASE)
            start_m = re.search(r"^DTSTART[^:]*:(.+)$", block, flags=re.MULTILINE | re.IGNORECASE)
            end_m = re.search(r"^DTEND[^:]*:(.+)$", block, flags=re.MULTILINE | re.IGNORECASE)
            if not summary_m or not start_m:
                continue
            title = summary_m.group(1).strip()[:200]
            start_dt = _parse_ics_dt(start_m.group(1))
            end_dt = _parse_ics_dt(end_m.group(1)) if end_m else (start_dt + timedelta(hours=1))
            eid = uuid.uuid4().hex[:12]
            conn.execute(
                "INSERT INTO events (id, title, start_iso, end_iso, updated_at) VALUES (?, ?, ?, ?, ?)",
                (eid, title, start_dt.isoformat(), end_dt.isoformat(), time.time()),
            )
            imported.append({"id": eid, "title": title, "start_iso": start_dt.isoformat()})
    if not imported:
        return PluginResult(False, "Could not parse any events from the ICS text.", "Nothing imported.")
    speech = f"Imported {len(imported)} event(s) into your calendar."
    return PluginResult(True, speech, speech, {"imported": imported})


@skill(
    ability_id="0096",
    name="manage_family_calendar",
    description="Keeps a shared family calendar.",
    triggers=["show the family calendar"],
    parameters={
        "type": "object",
        "properties": {
            "action": {"type": "string", "enum": ["add", "list"]},
            "title": {"type": "string", "minLength": 1, "maxLength": 200},
            "start_iso": {"type": "string", "minLength": 10, "maxLength": 64},
            "duration_minutes": {"type": "integer", "minimum": 5, "maximum": 1440},
            "member": {"type": "string", "minLength": 1, "maxLength": 80},
        },
        "required": ["action"],
        "additionalProperties": False,
    },
    permissions=["calendar", "files"],
)
def manage_family_calendar(params: dict[str, Any], ctx: PluginContext) -> PluginResult:
    action = params["action"]
    if action == "add":
        title = params.get("title", "").strip()
        start_raw = params.get("start_iso", "").strip()
        if not title or not start_raw:
            return PluginResult(False, "Please provide both title and start time.", "Missing details.")
        start_dt = _parse_dt(start_raw)
        end_dt = start_dt + timedelta(minutes=int(params.get("duration_minutes", 60)))
        member = params.get("member", "family").strip()
        eid = uuid.uuid4().hex[:12]
        with _db_connect(ctx, shared=True) as conn:
            conn.execute(
                "INSERT INTO events (id, title, start_iso, end_iso, member, updated_at) VALUES (?, ?, ?, ?, ?, ?)",
                (eid, title, start_dt.isoformat(), end_dt.isoformat(), member, time.time()),
            )
        speech = f"Added '{title}' for {member} to the shared family calendar on {start_dt.strftime('%Y-%m-%d %H:%M')}."
        return PluginResult(True, speech, speech, {"event_id": eid})
    with _db_connect(ctx, shared=True) as conn:
        rows = conn.execute("SELECT id, title, start_iso, member FROM events ORDER BY start_iso ASC").fetchall()
    if not rows:
        return PluginResult(True, "The shared family calendar has no events yet.", "Family calendar empty.", {"events": []})
    events = [dict(r) for r in rows]
    summary = "; ".join(f"{e['title']} ({e['member']}) at {e['start_iso']}" for e in events[:5])
    return PluginResult(True, f"Family calendar: {summary}.", summary, {"events": events})
