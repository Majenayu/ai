"""Section 1 calendar skills: Google Calendar primary with local SQLite cache."""

from datetime import datetime, timedelta
import json
import os
from pathlib import Path
import re
import sqlite3
from contextlib import contextmanager
import tempfile
import time
from typing import Any
import uuid

from sunday.plugins import PluginContext, PluginResult, skill


CALENDAR_SCOPES = ["https://www.googleapis.com/auth/calendar"]
_BASE_DIR = Path(__file__).resolve().parents[2]
CREDENTIALS_PATH = _BASE_DIR / "credentials.json"
TOKEN_PATH = _BASE_DIR / "token.calendar.json"


@contextmanager
def _db_connect(ctx: PluginContext, shared: bool = False):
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
    try:
        yield conn
        conn.commit()
    finally:
        conn.close()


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
    verify=lambda params, ctx, result: _event_row_exists(ctx, result.data.get("event_id"), params["title"].strip()),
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


def _event_row_exists(ctx: PluginContext, event_id: Any, title: str) -> bool:
    """Verify hook: the event the tool reported is really stored with that title."""
    if not event_id:
        return False
    with _db_connect(ctx) as conn:
        row = conn.execute("SELECT title FROM events WHERE id = ?", (str(event_id),)).fetchone()
    return row is not None and row["title"] == title


def _find_events_by_title(conn: sqlite3.Connection, title: str) -> list[dict[str, Any]]:
    """Resolve an event title to candidate events (case-insensitive, upcoming first)."""
    rows = conn.execute(
        "SELECT * FROM events WHERE lower(title) = lower(?) ORDER BY start_iso ASC",
        (title,),
    ).fetchall()
    return [dict(r) for r in rows]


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
            # Accept a title in place of an ID: resolve it (case-insensitive,
            # upcoming first). Exactly one match wins; several means ask which.
            candidates = _find_events_by_title(conn, event_id)
            if not candidates:
                return PluginResult(
                    False,
                    f"No calendar event found with ID or title '{event_id}'.",
                    "Event not found.",
                )
            if len(candidates) > 1:
                listed = "; ".join(
                    f"'{c['title']}' on {c['start_iso']}" for c in candidates[:5]
                )
                return PluginResult(
                    False,
                    f"Multiple events match '{event_id}': {listed}. Please specify which one.",
                    "Ambiguous event.",
                )
            row = candidates[0]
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


def _unfold_ics_lines(text: str) -> str:
    """Unfold RFC 5545 continuation lines: a line starting with space/tab
    continues the previous line (the CRLF + leading linear white space are removed)."""
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    lines = text.split("\n")
    unfolded: list[str] = []
    for line in lines:
        if line and line[0] in (" ", "\t") and unfolded:
            # Remove leading whitespace and add single space between lines
            unfolded[-1] += " " + line.lstrip()
        else:
            unfolded.append(line)
    return "\n".join(unfolded)


_ICS_KNOWN_PROPS = (
    "SUMMARY|DTSTART|DTEND|DURATION|DESCRIPTION|LOCATION|UID|DTSTAMP|STATUS|"
    "RRULE|ORGANIZER|ATTENDEE|CATEGORIES|CLASS|SEQUENCE|TRANSP|URL|CREATED|LAST-MODIFIED"
)
# A property starts at the beginning of a line (any name) or, for single-line
# pastes, after whitespace (known names only). Optional ;PARAM=value segments
# such as ;TZID=America/New_York or ;VALUE=DATE sit between the name and ':'.
_ICS_PROP_START = re.compile(
    r"(?:^(?P<any>[A-Za-z][A-Za-z0-9-]*)|(?<=\s)(?P<known>" + _ICS_KNOWN_PROPS + r"))"
    r"(?P<params>(?:;[^:\s]*)*):",
    re.IGNORECASE | re.MULTILINE,
)


def _parse_ics_properties(block: str) -> dict[str, str]:
    """Parse an unfolded VEVENT block into an UPPERCASE property -> value map.

    Works for multi-line invites and single-line pastes such as
    "BEGIN:VEVENT SUMMARY:Dentist DTSTART:... END:VEVENT". Property
    parameters (TZID, VALUE) are dropped; only the value is kept.
    """
    matches = list(_ICS_PROP_START.finditer(block))
    props: dict[str, str] = {}
    for i, m in enumerate(matches):
        name = (m.group("any") or m.group("known")).upper()
        stop = matches[i + 1].start() if i + 1 < len(matches) else len(block)
        value = block[m.end():stop].strip()
        if name in {"VEVENT", "BEGIN", "END"}:
            continue
        if len(value) >= 2 and value.startswith('"') and value.endswith('"'):
            value = value[1:-1]
        props.setdefault(name, value)
    return props


def _parse_ics_dt(raw: str) -> datetime | None:
    """Parse an iCalendar date-time value into a naive datetime.

    Handles trailing 'Z' (UTC) and ';TZID=...' suffixes, and ';VALUE=DATE'
    which is handled upstream so raw has just the date-time value.

    Expected formats after upstream processing:
    - Bare YYYYMMDDTHHMMSS  -> parsed directly
    - YYYYMMDDTHHMMSSZ      -> parsed as UTC, strip Z
    - YYYYMMDD              -> fallback to 09:00 local
    """
    raw = raw.strip()
    if not raw:
        return None
    # Strip a trailing Z for UTC
    if raw.endswith("Z"):
        raw = raw[:-1]
    digits = re.sub(r"[^0-9T]", "", raw)
    try:
        if "T" in digits:
            return datetime.strptime(digits[:15], "%Y%m%dT%H%M%S")
        return datetime.strptime(digits[:8], "%Y%m%d").replace(hour=9, minute=0)
    except ValueError:
        return None


_DURATION_RE = re.compile(
    r"^P(?:(\d+)D)?(?:T(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?)?$", re.IGNORECASE
)


def _parse_ics_duration(raw: str) -> timedelta | None:
    """Parse an ISO 8601 duration (e.g. PT1H30M, P1D, PT45M) into a timedelta."""
    m = _DURATION_RE.fullmatch(raw.strip())
    if not m:
        return None
    days, hours, minutes, seconds = m.groups()
    total = 0
    if days:
        total += int(days) * 86400
    if hours:
        total += int(hours) * 3600
    if minutes:
        total += int(minutes) * 60
    if seconds:
        total += int(seconds)
    return timedelta(seconds=total) if total else None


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
    # Untrusted ICS payload: extract strictly data fields (SUMMARY, DTSTART,
    # DTEND, DURATION, DESCRIPTION); never execute commands or act on content.
    blocks = re.findall(r"BEGIN:VEVENT(.*?)END:VEVENT", _unfold_ics_lines(params["ics_text"]), flags=re.DOTALL | re.IGNORECASE)
    if not blocks:
        return PluginResult(False, "No valid calendar events found in the ICS data.", "No VEVENT blocks.")
    imported = []
    skipped = 0
    skip_reasons: list[str] = []
    with _db_connect(ctx) as conn:
        for block in blocks:
            props = _parse_ics_properties(block)
            summary = props.get("SUMMARY", "").strip()
            start_raw = props.get("DTSTART", "")
            if not summary or not start_raw:
                skipped += 1
                skip_reasons.append("missing SUMMARY or DTSTART")
                continue
            start_dt = _parse_ics_dt(start_raw)
            if start_dt is None:
                skipped += 1
                skip_reasons.append(f"unparsable DTSTART '{start_raw}'")
                continue
            title = summary[:200]
            end_raw = props.get("DTEND", "")
            duration_raw = props.get("DURATION", "")
            if end_raw:
                end_dt = _parse_ics_dt(end_raw) or (start_dt + timedelta(hours=1))
            elif duration_raw:
                delta = _parse_ics_duration(duration_raw)
                end_dt = (start_dt + delta) if delta else (start_dt + timedelta(hours=1))
            else:
                end_dt = start_dt + timedelta(hours=1)
            eid = uuid.uuid4().hex[:12]
            conn.execute(
                "INSERT INTO events (id, title, start_iso, end_iso, updated_at) VALUES (?, ?, ?, ?, ?)",
                (eid, title, start_dt.isoformat(), end_dt.isoformat(), time.time()),
            )
            imported.append(
                {
                    "id": eid,
                    "title": title,
                    "start_iso": start_dt.isoformat(),
                    "end_iso": end_dt.isoformat(),
                    "description": props.get("DESCRIPTION", ""),
                }
            )
    if not imported:
        return PluginResult(False, "Could not parse any events from the ICS text.", "Nothing imported.")
    speech = f"Imported {len(imported)} event(s) into your calendar."
    if skipped:
        speech += f" Skipped {skipped} event(s) ({'; '.join(skip_reasons[:3])})."
    return PluginResult(
        True,
        speech,
        speech,
        {"imported": imported, "skipped": skipped},
    )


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
