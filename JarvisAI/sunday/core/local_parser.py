"""Fast deterministic local phrase & parameter parser for Sunday tools."""

from __future__ import annotations

from datetime import date, datetime, timedelta
import re
from typing import Any

from sunday.plugins.registry import PluginRegistry, ToolError, validate_arguments


_WEEKDAYS = {
    "monday": 0,
    "tuesday": 1,
    "wednesday": 2,
    "thursday": 3,
    "friday": 4,
    "saturday": 5,
    "sunday": 6,
}

_MONTHS = {
    "jan": 1, "january": 1,
    "feb": 2, "february": 2,
    "mar": 3, "march": 3,
    "apr": 4, "april": 4,
    "may": 5,
    "jun": 6, "june": 6,
    "jul": 7, "july": 7,
    "aug": 8, "august": 8,
    "sep": 9, "sept": 9, "september": 9,
    "oct": 10, "october": 10,
    "nov": 11, "november": 11,
    "dec": 12, "december": 12,
}

_PART_OF_DAY = {
    "morning": "09:00",
    "noon": "12:00",
    "afternoon": "14:00",
    "evening": "18:00",
    "night": "21:00",
    "midnight": "00:00",
}

_UNIT_ALIASES = {
    "kilometers": "km", "kilometer": "km", "kms": "km", "km": "km",
    "meters": "m", "meter": "m", "metres": "m", "metre": "m", "m": "m",
    "centimeters": "cm", "centimeter": "cm", "cm": "cm",
    "millimeters": "mm", "millimeter": "mm", "mm": "mm",
    "miles": "miles", "mile": "mile", "mi": "mi",
    "feet": "ft", "foot": "ft", "ft": "ft",
    "inches": "in", "inch": "in", "in": "in",
    "yards": "yd", "yard": "yd", "yd": "yd",
    "kilograms": "kg", "kilogram": "kg", "kilos": "kg", "kilo": "kg", "kg": "kg",
    "grams": "g", "gram": "g", "g": "g",
    "milligrams": "mg", "milligram": "mg", "mg": "mg",
    "pounds": "lb", "pound": "lb", "lbs": "lbs", "lb": "lb",
    "ounces": "oz", "ounce": "oz", "oz": "oz",
    "liters": "l", "liter": "l", "litres": "l", "litre": "l", "l": "l",
    "milliliters": "ml", "milliliter": "ml", "ml": "ml",
    "teaspoons": "tsp", "teaspoon": "tsp", "tsp": "tsp",
    "tablespoons": "tbsp", "tablespoon": "tbsp", "tbsp": "tbsp",
    "cups": "cup", "cup": "cup",
    "gallons": "gal", "gallon": "gal", "gal": "gal",
    "celsius": "c", "c": "c", "fahrenheit": "f", "f": "f",
}

_KITCHEN_UNITS = {"c", "f", "celsius", "fahrenheit", "tsp", "tbsp", "cup", "cups", "ml", "l", "g", "kg", "oz", "lb"}

_CURRENCIES = {
    "USD", "EUR", "GBP", "INR", "JPY", "AUD", "CAD", "CHF", "CNY", "SGD",
    "AED", "NZD", "HKD", "SEK", "NOK", "MXN", "BRL", "ZAR", "KRW",
}


def parse_date_phrase(text: str, today: date | None = None) -> str | None:
    """Extract an ISO YYYY-MM-DD date from natural phrases."""
    ref = today or date.today()
    lower = text.lower()
    iso_m = re.search(r"\b(\d{4}-\d{2}-\d{2})\b", lower)
    if iso_m:
        try:
            date.fromisoformat(iso_m.group(1))
            return iso_m.group(1)
        except ValueError:
            pass
    if "day after tomorrow" in lower:
        return (ref + timedelta(days=2)).isoformat()
    if "tomorrow" in lower or "tmrw" in lower or "tomorow" in lower:
        return (ref + timedelta(days=1)).isoformat()
    if "yesterday" in lower:
        return (ref - timedelta(days=1)).isoformat()
    if "today" in lower or "tonight" in lower:
        return ref.isoformat()

    wd_m = re.search(
        r"\b(?:(next|this)\s+)?(monday|tuesday|wednesday|thursday|friday|saturday|sunday)\b",
        lower,
    )
    if wd_m:
        target_wd = _WEEKDAYS[wd_m.group(2)]
        delta = (target_wd - ref.weekday()) % 7
        if delta == 0 and wd_m.group(1) == "next":
            delta = 7
        elif wd_m.group(1) == "next" and delta < 7:
            delta += 7 if delta == 0 else 0
        return (ref + timedelta(days=delta)).isoformat()

    md_m = re.search(
        r"\b(jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|jun(?:e)?|jul(?:y)?|"
        r"aug(?:ust)?|sep(?:t(?:ember)?)?|oct(?:ober)?|nov(?:ember)?|dec(?:ember)?)\s+"
        r"(\d{1,2})(?:st|nd|rd|th)?(?:,?\s*(\d{4}))?\b",
        lower,
    )
    if md_m:
        month = _MONTHS[md_m.group(1)]
        day = int(md_m.group(2))
        year = int(md_m.group(3)) if md_m.group(3) else ref.year
        try:
            parsed = date(year, month, day)
            if not md_m.group(3) and parsed < ref:
                parsed = date(year + 1, month, day)
            return parsed.isoformat()
        except ValueError:
            pass

    dm_m = re.search(
        r"\b(\d{1,2})(?:st|nd|rd|th)?\s+"
        r"(jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|jun(?:e)?|jul(?:y)?|"
        r"aug(?:ust)?|sep(?:t(?:ember)?)?|oct(?:ober)?|nov(?:ember)?|dec(?:ember)?)"
        r"(?:\s+(\d{4}))?\b",
        lower,
    )
    if dm_m:
        day = int(dm_m.group(1))
        month = _MONTHS[dm_m.group(2)]
        year = int(dm_m.group(3)) if dm_m.group(3) else ref.year
        try:
            parsed = date(year, month, day)
            if not dm_m.group(3) and parsed < ref:
                parsed = date(year + 1, month, day)
            return parsed.isoformat()
        except ValueError:
            pass

    return None


def parse_time_phrase(text: str) -> str | None:
    """Extract HH:MM (24h) from natural clock or part-of-day phrases."""
    lower = text.lower()
    ampm_m = re.search(r"\b(\d{1,2})(?::(\d{2}))?\s*(a\.?m\.?|p\.?m\.?)\b", lower)
    if ampm_m:
        hh = int(ampm_m.group(1))
        mm = int(ampm_m.group(2) or 0)
        mer = ampm_m.group(3).replace(".", "")
        if 1 <= hh <= 12 and 0 <= mm <= 59:
            if mer == "pm" and hh != 12:
                hh += 12
            elif mer == "am" and hh == 12:
                hh = 0
            return f"{hh:02d}:{mm:02d}"

    hm_m = re.search(r"\b([01]?\d|2[0-3]):([0-5]\d)\b", lower)
    if hm_m:
        return f"{int(hm_m.group(1)):02d}:{int(hm_m.group(2)):02d}"

    for word, hhmm in _PART_OF_DAY.items():
        if re.search(rf"\b{word}\b", lower):
            return hhmm
    return None


def parse_datetime_iso(text: str, default_time: str = "09:00") -> str | None:
    """Combine date and time phrases into YYYY-MM-DDTHH:MM:00."""
    date_str = parse_date_phrase(text)
    time_str = parse_time_phrase(text)
    if date_str is None and time_str is None:
        return None
    if date_str is None:
        now = datetime.now()
        hh, mm = map(int, time_str.split(":"))
        candidate = now.replace(hour=hh, minute=mm, second=0, microsecond=0)
        if candidate <= now:
            candidate += timedelta(days=1)
        return candidate.strftime("%Y-%m-%dT%H:%M:00")
    return f"{date_str}T{time_str or default_time}:00"


def parse_duration_seconds(text: str) -> float | None:
    """Parse duration expressions like '5 minutes', '1.5 hours', '30 secs'."""
    lower = text.lower()
    total = 0.0
    matched = False
    for num_str, unit in re.findall(
        r"(\d+(?:\.\d+)?)\s*[-]?\s*(hours?|hrs?|hr|minutes?|mins?|min|seconds?|secs?|sec)\b",
        lower,
    ):
        matched = True
        val = float(num_str)
        if unit.startswith("h"):
            total += val * 3600.0
        elif unit.startswith("m"):
            total += val * 60.0
        else:
            total += val
    return total if matched and total > 0 else None


def parse_duration_minutes(text: str) -> int | None:
    secs = parse_duration_seconds(text)
    if secs is None:
        return None
    return max(1, int(round(secs / 60.0)))


def split_items(text: str) -> list[str]:
    """Split comma/and-separated user list items cleanly."""
    parts = re.split(r"\s*,\s*|\s+and\s+", text.strip())
    return [part.strip(" .!?") for part in parts if part.strip(" .!?")]


def _normalize_unit(token: str) -> str:
    cleaned = token.strip().lower().rstrip(".")
    return _UNIT_ALIASES.get(cleaned, cleaned)


def _match_rule(raw: str) -> tuple[str, dict[str, Any]] | None:
    text = re.sub(r"\s+", " ", raw.strip())
    lower = text.lower().rstrip(" .!?")

    # ── 1. CALENDAR (0002-0005, 0080, 0096) ───────────────────────────────────
    if "begin:vevent" in lower:
        idx = lower.index("begin:vevent")
        return "import_calendar_ics", {"ics_text": text[idx:]}

    m = re.fullmatch(
        r"(?:check|show|find|detect)(?: my)?(?: calendar)?(?: for)? (?:clashes|conflicts|overlaps)(?: on (?P<d>.+))?",
        lower,
    )
    if m:
        args: dict[str, Any] = {}
        if m.group("d"):
            d = parse_date_phrase(m.group("d"))
            if d:
                args["date_str"] = d
        return "detect_calendar_clashes", args

    m = re.search(
        r"\bfind (?:a )?free (?:(?P<mins>\d+)\s*(?:minute|min)s?\s+)?slot(?:\s+(?:on\s+)?(?P<d>.+))?$",
        lower,
    )
    if m:
        d = parse_date_phrase(m.group("d") or lower) or date.today().isoformat()
        args = {"date_str": d}
        if m.group("mins"):
            args["duration_minutes"] = int(m.group("mins"))
        return "find_free_slot", args

    if re.search(r"\bfamily calendar\b", lower):
        if any(tok in lower for tok in ("add ", "schedule ", "put ")):
            dt_iso = parse_datetime_iso(text) or f"{date.today().isoformat()}T18:00:00"
            title_m = re.search(r"(?:add|schedule|put)\s+(.+?)\s+(?:to|on)\s+(?:the\s+)?family calendar", text, re.I)
            title = title_m.group(1).strip() if title_m else "Family event"
            return "manage_family_calendar", {"action": "add", "title": title, "start_iso": dt_iso}
        return "manage_family_calendar", {"action": "list"}

    m = re.match(
        r"^(?:reschedule|move)\s+(?:the\s+)?(?:meeting|event)?\s*(?P<target>.+?)\s+to\s+(?P<when>.+)$",
        text,
        re.I,
    )
    if m:
        dt_iso = parse_datetime_iso(m.group("when"))
        if dt_iso:
            target = m.group("target").strip(" \"'")
            return "reschedule_meeting", {"event_id": target, "new_start_iso": dt_iso}

    m = re.match(
        r"^(?:schedule|book|add|create)\s+(?:a\s+|an\s+)?(?:calendar\s+)?(?:event|meeting|appointment)?\s*(?P<rest>.+)$",
        text,
        re.I,
    )
    if m and any(k in lower for k in ("calendar", "meeting", "sync", "appointment", "event", " at ", " on ", "tomorrow")):
        rest = m.group("rest").strip()
        if not any(k in lower for k in ("to-do", "todo", "to do", "shopping", "goal", "habit", "reminder", "alarm", "bill", "deadline")):
            dt_iso = parse_datetime_iso(rest)
            if dt_iso:
                title = re.sub(
                    r"\b(?:on|at|for|tomorrow|today|next\s+\w+|\d{4}-\d{2}-\d{2}|"
                    r"\d{1,2}(?::\d{2})?\s*(?:am|pm|a\.m\.|p\.m\.)?|"
                    r"morning|afternoon|evening)\b.*$",
                    "",
                    rest,
                    flags=re.I,
                ).strip(" ,.-") or rest[:80]
                return "create_calendar_event", {"title": title, "start_iso": dt_iso}

    # ── 2. REMINDERS, ALARMS, TIMERS, STOPWATCH (0006-0013, 0045-0047, 0081) ─
    if "location" in lower or re.search(r"\bwhen i (?:arrive|get|reach|leave)\b", lower):
        m = re.search(
            r"when i (?P<ev>arrive|get|reach|leave)(?: at| to| from)?\s+(?P<place>.+?)\s+(?:to\s+)?(?P<msg>.+)$",
            text,
            re.I,
        )
        if m:
            ev = "leave" if m.group("ev").lower() == "leave" else "arrive"
            return "set_location_reminder", {
                "place": m.group("place").strip(),
                "event": ev,
                "message": m.group("msg").strip(),
            }

    if re.search(r"\bsnooze\b", lower):
        mins = parse_duration_minutes(lower)
        args = {"minutes": mins} if mins else {}
        return "snooze_reminder", args

    if re.search(r"\bgentle\s+(?:wake(?:\s+up)?\s+)?alarm\b", lower):
        t_str = parse_time_phrase(lower) or "07:00"
        return "gentle_wake_alarm", {"time_str": t_str}

    if re.search(r"\balarms?\b|\bwake\s+me\b", lower):
        if any(w in lower for w in ("list", "show", "check", "what", "my alarms")):
            return "manage_alarm", {"action": "list"}
        if re.search(r"\b(?:cancel|delete|remove|stop|turn off)\b", lower):
            lbl_m = re.search(r"(?:cancel|delete|remove|stop|turn off)\s+(?:the\s+|my\s+)?(.+?)\s*alarm", text, re.I)
            args = {"action": "cancel"}
            if lbl_m and lbl_m.group(1).strip():
                args["label"] = lbl_m.group(1).strip()
            return "manage_alarm", args
        t_str = parse_time_phrase(lower)
        if t_str:
            return "manage_alarm", {"action": "set", "time_str": t_str}

    if re.search(r"\bpomodoro\b", lower):
        if re.search(r"\b(?:stop|cancel|end)\b", lower):
            return "pomodoro_timer", {"action": "stop"}
        if re.search(r"\b(?:status|check|how much|left)\b", lower):
            return "pomodoro_timer", {"action": "status"}
        mins = parse_duration_minutes(lower)
        args = {"action": "start"}
        if mins and 1 <= mins <= 90:
            args["work_minutes"] = mins
        return "pomodoro_timer", args

    if re.search(r"\btimers?\b", lower):
        if any(w in lower for w in ("list", "show", "active", "check", "what")):
            return "manage_timer", {"action": "list"}
        if re.search(r"\b(?:cancel|stop|delete|end)\b", lower):
            nm = re.search(r"(?:cancel|stop|delete|end)\s+(?:the\s+|my\s+)?(?P<n>.+?)\s+timer", text, re.I)
            args = {"action": "cancel"}
            if nm and nm.group("n").strip():
                args["name"] = nm.group("n").strip()
            return "manage_timer", args
        secs = parse_duration_seconds(lower)
        if secs:
            nm = re.search(
                r"(?:hours?|hrs?|minutes?|mins?|seconds?|secs?)\s+(?:for\s+)?(?P<name>[a-z0-9 _-]+?)\s+timer|"
                r"timer\s+(?:for\s+)?(?P<name2>[a-z0-9 _-]+)$",
                lower,
            )
            args = {"action": "start", "seconds": secs}
            chosen = (nm.group("name") or nm.group("name2")) if nm else ""
            if chosen and not re.search(r"\b(?:seconds?|secs?|minutes?|mins?|hours?|hrs?)\b", chosen):
                args["name"] = chosen.strip()
            return "manage_timer", args

    if re.search(r"\bstopwatch\b", lower):
        if re.search(r"\blaps?\b", lower):
            return "stopwatch_action", {"action": "lap"}
        if re.search(r"\b(?:stop|pause|end|halt)\b", lower):
            return "stopwatch_action", {"action": "stop"}
        if re.search(r"\b(?:status|check|elapsed)\b", lower):
            return "stopwatch_action", {"action": "status"}
        return "stopwatch_action", {"action": "start"}

    if re.search(r"\bbill\b", lower) and any(k in lower for k in ("remind", "remidn", "due", "pay")):
        d = parse_date_phrase(lower)
        bm = re.search(r"(?:about|for|my)\s+(?P<bill>.+?)\s+bill", text, re.I)
        bill = bm.group("bill").strip() if bm else "utility"
        if d:
            return "set_bill_reminder", {"bill_name": bill, "due_date": d}

    if "free trial" in lower or ("trial" in lower and any(k in lower for k in ("watch", "remind", "remidn", "ending", "cancel"))):
        d = parse_date_phrase(lower)
        sm = re.search(r"(?:watch|track|remind.*about)\s+(?:my\s+)?(?P<svc>.+?)\s+(?:free\s+)?trial", text, re.I)
        svc = sm.group("svc").strip() if sm else "subscription"
        if d:
            return "set_trial_guard", {"service_name": svc, "end_date": d}

    if re.search(r"\bdeadlines?\b", lower):
        if any(k in lower for k in ("check", "list", "show", "my deadlines")):
            return "deadline_countdown", {"action": "check"}
        d = parse_date_phrase(lower)
        tm = re.search(r"deadline\s+(?:for\s+)?(?P<t>.+?)\s+(?:on|due|by|for)\s+", text, re.I)
        if d and tm:
            return "deadline_countdown", {"action": "set", "title": tm.group("t").strip(), "target_date": d}

    if re.search(r"\bpick\s*up\b|\bpickup\b", lower) and re.search(r"\b(?:remind|remidn|remnd|at|on|by)\b", lower):
        t_str = parse_time_phrase(lower) or "17:00"
        dt_iso = parse_datetime_iso(text, default_time=t_str) or f"{date.today().isoformat()}T{t_str}:00"
        im = re.search(r"pick\s*up\s+(?:the\s+)?(?P<item>.+?)(?:\s+from\s+(?P<place>.+?))?(?:\s+(?:at|on|by)\s+.+)?$", text, re.I)
        item = im.group("item").strip() if im else "package"
        item = re.sub(r"\s+(?:at|on)\s+.*$", "", item, flags=re.I).strip()
        args = {"item": item, "at_iso": dt_iso}
        if im and im.group("place"):
            args["place"] = re.sub(r"\s+(?:at|on)\s+.*$", "", im.group("place"), flags=re.I).strip()
        return "set_pickup_reminder", args

    # Health reminders before generic time reminder ("drink water every hour", "medicine")
    if re.search(r"\bmedicine|medication|pill|tablet|vitamin\b", lower) and any(k in lower for k in ("remind", "remidn", "list", "took", "taken", "cancel")):
        if any(k in lower for k in ("list", "show", "check")):
            return "medicine_reminder", {"action": "list"}
        if "took" in lower or "taken" in lower:
            mm = re.search(r"(?:took|taken)\s+(?:my\s+)?(?P<m>.+)$", text, re.I)
            return "medicine_reminder", {"action": "taken", "medicine": (mm.group("m").strip() if mm else "medicine")}
        t_str = parse_time_phrase(lower) or "08:00"
        mm = re.search(r"(?:take|for)\s+(?:my\s+)?(?P<m>.+?)(?:\s+at\s+|$)", text, re.I)
        return "medicine_reminder", {"action": "set", "medicine": (mm.group("m").strip() if mm else "medicine"), "time_of_day": t_str}

    if re.search(r"\bwater\b", lower) and any(k in lower for k in ("remind", "remidn", "drink", "log", "cup", "stop", "status")):
        if re.search(r"\bstop\b", lower):
            return "water_reminder", {"action": "stop"}
        if "log" in lower or "drank" in lower:
            return "water_reminder", {"action": "log"}
        if "status" in lower or "how much" in lower or "how many" in lower:
            return "water_reminder", {"action": "status"}
        mins = parse_duration_minutes(lower) or 60
        return "water_reminder", {"action": "start", "interval_minutes": max(10, min(360, mins))}

    if re.search(r"\b(?:posture|ergonomic|sit\s+straight|stretch\s+reminders?)\b", lower) or (
        "stretch" in lower and re.search(r"\bevery\b|\bstart\b|\bstop\b", lower)
    ):
        if re.search(r"\bstop\b", lower):
            return "posture_reminder", {"action": "stop"}
        mins = parse_duration_minutes(lower)
        args = {"action": "start"}
        if mins:
            args["interval_minutes"] = max(10, min(240, mins))
        return "posture_reminder", args

    if re.search(r"\beye\s*care|rest.*eyes|eye\s*break\b", lower):
        if re.search(r"\bstop\b", lower):
            return "eye_care_reminder", {"action": "stop"}
        mins = parse_duration_minutes(lower)
        args = {"action": "start"}
        if mins:
            args["interval_minutes"] = max(10, min(120, mins))
        return "eye_care_reminder", args

    # Recurring & generic time reminders (handles "remind me...", typos like "remidn", and "in 10 second to stretch")
    if re.search(r"\b(?:remind|remidn|remnd|reminde|rmind|reminder)\b", lower) or re.match(
        r"^(?:in|after|next)\s+\d+(?:\.\d+)?\s*(?:hours?|hrs?|minutes?|mins?|seconds?|secs?)\s+to\s+.+$",
        lower,
    ):
        rec_m = re.search(r"\b(daily|every\s+day|weekly|every\s+week|monthly|every\s+month|every\s+(?:monday|tuesday|wednesday|thursday|friday|saturday|sunday))\b", lower)
        if rec_m:
            token = rec_m.group(1)
            interval = "monthly" if "month" in token else ("weekly" if ("week" in token or token.startswith("every ") and any(w in token for w in _WEEKDAYS)) else "daily")
            t_str = parse_time_phrase(lower) or "09:00"
            msg_m = re.search(r"\bto\s+(?P<msg>.+)$", text, re.I)
            msg = msg_m.group("msg").strip() if msg_m else re.sub(r"^remind\w*\s+me\s*", "", text, flags=re.I).strip()
            return "set_recurring_reminder", {"message": msg or "Reminder", "interval": interval, "time_of_day": t_str}

        secs = parse_duration_seconds(lower)
        if secs and re.search(r"\b(?:in|next|after|for)\s+\d+", lower):
            msg_m = re.search(r"\bto\s+(?P<msg>.+)$", text, re.I)
            msg = msg_m.group("msg").strip() if msg_m else "Reminder"
            if secs < 60 or re.search(r"\bseconds?|secs?\b", lower):
                return "set_time_reminder", {"message": msg, "in_seconds": max(1, int(round(secs)))}
            return "set_time_reminder", {"message": msg, "in_minutes": max(1, int(round(secs / 60.0)))}

        dt_iso = parse_datetime_iso(text)
        if dt_iso:
            msg_m = re.search(r"\bto\s+(?P<msg>.+)$", text, re.I)
            msg = msg_m.group("msg").strip() if msg_m else "Reminder"
            return "set_time_reminder", {"message": msg, "at_iso": dt_iso}

    # ── 3. TASKS & LISTS (0014-0020, 0097) ────────────────────────────────────
    if re.search(r"\bchore\s*points?\b", lower):
        km = re.search(r"(?:check\s+)?(?P<kid>[A-Za-z]+)'s\s+chore\s+points", text, re.I)
        if km:
            return "chore_reward_tracker", {"action": "balance", "kid_name": km.group("kid")}
        am = re.search(r"(?:award|give)\s+(?P<pts>\d+)\s+points?\s+to\s+(?P<kid>[A-Za-z]+)(?:\s+for\s+(?P<chore>.+))?", text, re.I)
        if am:
            args = {"action": "award", "kid_name": am.group("kid"), "points": int(am.group("pts"))}
            if am.group("chore"):
                args["chore"] = am.group("chore").strip()
            return "chore_reward_tracker", args

    if re.search(r"\b(?:ran|run|running)\s+out\s+of\b", lower):
        im = re.search(r"(?:ran|run|running)\s+out\s+of\s+(?P<item>.+)$", text, re.I)
        if im:
            return "note_restock", {"item": im.group("item").strip(" .!?")}

    if re.search(r"\bshopping\s*list\b", lower):
        if any(w in lower for w in ("read", "show", "list", "what", "check")):
            return "manage_shopping_list", {"action": "list"}
        if "clear" in lower:
            return "manage_shopping_list", {"action": "clear"}
        rm = re.search(r"(?:remove|delete)\s+(?P<item>.+?)\s+from\s+(?:my\s+|the\s+)?shopping\s*list", text, re.I)
        if rm:
            return "manage_shopping_list", {"action": "remove", "item": rm.group("item").strip()}
        am = re.search(r"(?:add|put)\s+(?P<item>.+?)\s+to\s+(?:my\s+|the\s+)?shopping\s*list", text, re.I)
        if am:
            return "manage_shopping_list", {"action": "add", "item": am.group("item").strip()}

    if re.search(r"\bsort\b.*\btasks?\b", lower) or "priority order" in lower:
        return "sort_tasks_by_priority", {}

    if re.search(r"\bbreak\s+down\b.*\btask\b|\bsplit\b.*\btask\b", lower):
        bm = re.search(r"(?:break\s+down|split)\s+(?:my\s+)?(?P<t>.+?)\s+task", text, re.I)
        if bm:
            return "break_down_task", {"title": bm.group("t").strip()}

    if re.search(r"\b(?:due\s+today|tasks?\s+(?:are\s+)?due\s+today)\b", lower):
        return "read_due_today", {}

    if re.search(r"\broll\b.*\btasks?\b", lower):
        return "roll_unfinished_tasks", {}

    if re.search(r"\b(?:to[-\s]?do\s*(?:list)?|tasks?)\b", lower):
        if any(w in lower for w in ("show", "list", "read", "what", "check")):
            return "manage_todo", {"action": "list"}
        am = re.search(r"(?:add|create)\s+(?P<t>.+?)\s+(?:to\s+(?:my\s+)?)?(?:to[-\s]?do(?:\s+list)?|tasks?)", text, re.I)
        if am:
            prio = "high" if "high priority" in lower else ("low" if "low priority" in lower else "medium")
            title = re.sub(r"\b(?:high|medium|low)\s+priority\b", "", am.group("t"), flags=re.I).strip()
            args: dict[str, Any] = {"action": "add", "title": title or am.group("t").strip(), "priority": prio}
            d = parse_date_phrase(lower)
            if d:
                args["due_date"] = d
            return "manage_todo", args
        cm = re.search(r"(?:complete|finish|mark\s+done|done)\s+(?:task\s+)?(?P<t>.+)$", text, re.I)
        if cm:
            return "manage_todo", {"action": "complete", "title": cm.group("t").strip()}
        dm = re.search(r"(?:delete|remove)\s+(?:task\s+)?(?P<t>.+)$", text, re.I)
        if dm:
            return "manage_todo", {"action": "delete", "title": dm.group("t").strip()}

    # ── 4. PERSONAL NOTES & JOURNAL (0021-0025) ───────────────────────────────
    if re.search(r"\bmemory\s+lane\b", lower):
        return "memory_lane", {}

    if re.search(r"\bjournal\b", lower):
        if "prompt" in lower:
            return "journal_entry", {"action": "prompt"}
        if any(w in lower for w in ("list", "show", "read", "recent")):
            return "journal_entry", {"action": "list"}
        jm = re.search(r"(?:write|add|save|record)\s+(?:in\s+)?(?:my\s+)?journal[:\s]+(?P<e>.+)$", text, re.I)
        if jm:
            return "journal_entry", {"action": "write", "entry": jm.group("e").strip()}

    if re.search(r"\bclean(?:\s+up)?\b.*\bnote\b", lower):
        return "clean_note", {}

    if re.search(r"\bsearch\b.*\bnotes?\b", lower):
        qm = re.search(r"notes?\s+(?:for|about)\s+(?P<q>.+)$", text, re.I)
        args = {"query": qm.group("q").strip()} if qm else {}
        return "search_notes", args

    m = re.match(r"^(?:take|save|make|add|write)\s+(?:a\s+)?(?:quick\s+|voice\s+)?note[:\s]+(?P<c>.+)$", text, re.I)
    if m:
        return "take_voice_note", {"content": m.group("c").strip()}

    # ── 5. BRIEFINGS, ROUTINES, EVENTS (0026-0028, 0032-0035, 0048-0049, 0064, 0079)
    if "morning briefing" in lower:
        return "morning_briefing", {}
    if "evening briefing" in lower:
        return "evening_briefing", {}
    if re.search(r"\bplan\s+(?:my\s+)?week\b", lower):
        gm = re.search(r"(?:around|for|with)\s+(?P<g>.+)$", text, re.I)
        goals = split_items(gm.group("g")) if gm else ["Focus work", "Exercise"]
        return "weekly_planner", {"goals": goals or ["Focus work"]}

    if re.search(r"\bdistraction\s+blocker\b", lower):
        if "stop" in lower or "off" in lower:
            return "distraction_blocker", {"action": "stop"}
        if "status" in lower or "check" in lower:
            return "distraction_blocker", {"action": "status"}
        mins = parse_duration_minutes(lower) or 25
        return "distraction_blocker", {"action": "start", "duration_minutes": max(5, min(480, mins))}

    if re.search(r"\bwork\s+mode\b", lower):
        return "start_work_mode", {}
    if re.search(r"\bbedtime\s+routine\b", lower):
        return "bedtime_routine", {}

    m = re.search(r"\brun\s+(?:my\s+)?(?P<name>.+?)\s+routine\b", lower)
    if m:
        return "run_routine", {"action": "run", "name": m.group("name").strip()}
    if re.search(r"\blist\s+(?:my\s+)?routines\b", lower):
        return "run_routine", {"action": "list"}

    if re.search(r"\bparty\b", lower) and any(k in lower for k in ("plan", "organize")):
        tm = re.search(r"plan\s+(?:a\s+)?(?P<t>.+?party.*?)$", text, re.I)
        return "plan_party", {"title": tm.group("t").strip() if tm else "Party"}

    m = re.search(
        r"send\s+(?:party\s+)?invitations?\s+for\s+(?P<title>.+?)\s+to\s+(?P<guests>.+)$",
        text,
        re.I,
    )
    if m:
        guests = split_items(m.group("guests"))
        if guests:
            return "send_invitation", {"event_title": m.group("title").strip(), "guests": guests}

    if re.search(r"\brsvps?\b", lower):
        tm = re.search(r"rsvps?\s+(?:for\s+)?(?P<t>.+)$", text, re.I)
        return "track_invitation_rsvp", {"event_title": tm.group("t").strip() if tm else "Party"}

    if re.search(r"\bpeak\s+energy\b|\benergy\s+planner\b|\bmost\s+energetic\b", lower):
        tm = re.search(r"hard\s+tasks?\s+(?P<tasks>.+?)\s+(?:for|during)\s+", text, re.I)
        tasks = split_items(tm.group("tasks")) if tm else ["Deep work"]
        return "energy_planner", {"tasks": tasks or ["Deep work"]}

    m = re.search(r"plan\s+(?:our\s+|my\s+)?anniversary\s+(?:for\s+)?(?P<person>.+?)\s+(?:on\s+)?(?P<when>\d{4}-\d{2}-\d{2}.*)$", text, re.I)
    if m:
        d = parse_date_phrase(m.group("when")) or date.today().isoformat()
        return "plan_anniversary", {"person": m.group("person").strip(), "anniversary_date": d}

    # ── 6. HABITS & GOALS & SLEEP (0029-0031, 0086) ───────────────────────────
    if re.search(r"\bgoals?\b", lower):
        if any(w in lower for w in ("check", "list", "show", "my goals")):
            return "manage_goals", {"action": "list"}
        am = re.search(r"(?:add|set)\s+(?:a\s+)?goal\s+(?P<t>.+)$", text, re.I)
        if am:
            return "manage_goals", {"action": "add", "title": am.group("t").strip()}

    if re.search(r"\bhabits?|streaks?\b", lower):
        if any(w in lower for w in ("check", "list", "show", "my habit")):
            return "track_habit", {"action": "list"}
        cm = re.search(r"(?:check\s*in|completed|did)\s+(?:habit\s+)?(?P<n>.+)$", text, re.I)
        if cm:
            return "track_habit", {"action": "checkin", "name": cm.group("n").strip()}
        am = re.search(r"(?:add|track)\s+(?:habit\s+)?(?P<n>.+)$", text, re.I)
        if am:
            return "track_habit", {"action": "add", "name": am.group("n").strip()}

    if re.search(r"\bsleep\b|\bbedtime\b", lower) and re.search(r"\bwake\s*up\b", lower):
        t_str = parse_time_phrase(lower)
        if t_str:
            return "sleep_coach", {"wake_time": t_str}

    # ── 7. MEMORY, CONTACTS, PASSWORD, VAULT (0036-0044, 0092) ────────────────
    if re.search(r"\bbirthdays?\b", lower):
        if any(w in lower for w in ("check", "list", "show", "upcoming")):
            return "birthday_keeper", {"action": "upcoming"}
        bm = re.search(r"(?P<n>[A-Za-z ]+?)'s\s+birthday\s+(?:is\s+)?(?:on\s+)?(?P<d>.+)$", text, re.I)
        if bm:
            d = parse_date_phrase(bm.group("d"))
            if d:
                return "birthday_keeper", {"action": "add", "name": bm.group("n").strip(), "date_str": d, "kind": "birthday"}

    m = re.search(r"(?:suggest|recommend|find)\s+(?:a\s+)?gift\s+for\s+(?P<p>.+)$", text, re.I)
    if m:
        return "gift_advisor", {"person": m.group("p").strip(" .?")}

    if re.search(r"\bcontacts?\b", lower):
        if any(w in lower for w in ("list", "show", "all")):
            return "manage_contacts", {"action": "list"}
        fm = re.search(r"(?:find|look up|get)\s+contact\s+(?P<n>.+)$", text, re.I)
        if fm:
            return "manage_contacts", {"action": "find", "name": fm.group("n").strip()}

    m = re.search(r"how do i know (?P<p>.+)$", text, re.I)
    if m:
        return "relationship_memory", {"action": "recall", "person": m.group("p").strip(" .?")}

    if re.search(r"\b(?:remembered\s+facts|list\s+(?:my\s+)?facts)\b", lower):
        return "fact_memory", {"action": "list"}
    m = re.match(r"^(?:remember\s+that|save\s+fact)\s+(?P<k>.+?)\s+is\s+(?P<v>.+)$", text, re.I)
    if m:
        return "fact_memory", {"action": "save", "key": m.group("k").strip(), "value": m.group("v").strip()}

    m = re.match(r"^forget\s+(?:my\s+|that\s+)?(?P<k>.+)$", text, re.I)
    if m and not any(w in lower for w in ("this chat", "this conversation")):
        return "forget_memory", {"key": m.group("k").strip(" .?")}

    m = re.search(r"where did i (?:put|leave)\s+(?:my\s+)?(?P<item>.+)$", text, re.I)
    if m:
        return "item_location_memory", {"action": "recall", "item": m.group("item").strip(" .?")}
    m = re.search(r"(?:i left|i put)\s+(?:my\s+)?(?P<item>.+?)\s+(?:on|in|at|under|by)\s+(?P<loc>.+)$", text, re.I)
    if m:
        return "item_location_memory", {"action": "save", "item": m.group("item").strip(), "location": m.group("loc").strip()}

    if "password manager" in lower or any(pm in lower for pm in ("keepassxc", "bitwarden", "1password")):
        mgr = next((pm for pm in ("keepassxc", "bitwarden", "1password") if pm in lower), "keepassxc")
        return "open_password_manager", {"manager": mgr}

    if re.search(r"\bdocument\s+expiry\b|\bexpir(?:y|ing)\s+dates?\b", lower):
        return "document_expiry_keeper", {"action": "check"}

    if re.search(r"\bvault\b", lower):
        if any(w in lower for w in ("list", "show", "what")):
            return "document_vault", {"action": "list"}

    # ── 8. COOKING (0050-0055) ────────────────────────────────────────────────
    if re.search(r"\bgrocery\s+list\b", lower):
        return "build_grocery_list", {}
    if re.search(r"\bmeal\s*plan\b|\bmeals?\s+for\s+the\s+week\b", lower):
        return "plan_weekly_meals", {}
    if re.search(r"\brecipe\s+step\b", lower):
        act = "prev" if "prev" in lower else ("repeat" if "repeat" in lower else "next")
        return "read_recipe_step", {"action": act}

    m = re.search(
        r"scale\s+(?:a\s+)?(?P<base>\d+(?:\.\d+)?)[- ]serving\s+recipe\s+of\s+(?P<amt>\d+(?:\.\d+)?)\s*(?P<unit>[a-zA-Z]+)\s+(?P<name>.+?)\s+for\s+(?P<target>\d+(?:\.\d+)?)\s*(?:people|servings)?$",
        text,
        re.I,
    )
    if m:
        return "scale_recipe", {
            "base_servings": float(m.group("base")),
            "target_servings": float(m.group("target")),
            "ingredients": [{"name": m.group("name").strip(), "amount": float(m.group("amt")), "unit": m.group("unit").strip()}],
        }

    m = re.search(r"what can i cook with (?P<ings>.+)$", text, re.I)
    if m:
        ings = split_items(m.group("ings"))
        if ings:
            return "fridge_chef", {"ingredients": ings}

    # ── 9. HOUSEHOLD (0056-0060, 0087-0091, 0093) ─────────────────────────────
    if re.search(r"\bstain|care label|laundry|wash\b", lower):
        return "laundry_helper", {"topic": text}
    if re.search(r"\bchore\s+rotation\b", lower):
        if "rotate" in lower:
            return "cleaning_planner", {"action": "rotate"}
        return "cleaning_planner", {"action": "list"}
    m = re.search(
        r"packing\s+list\s+for\s+(?:a\s+)?(?:(?P<days>\d+)\s*day\s+)?(?:(?P<kind>business|leisure)\s+)?trip\s+to\s+(?P<dest>.+)$",
        text,
        re.I,
    )
    if m:
        args = {"destination": m.group("dest").strip(" .?")}
        if m.group("days"):
            args["days"] = int(m.group("days"))
        if m.group("kind"):
            args["trip_type"] = m.group("kind").lower()
        return "packing_helper", args
    if re.search(r"\bmove\s+(?:checklist|plan)\b", lower):
        return "move_planner", {"action": "init" if "start" in lower or "create" in lower else "status"}
    if re.search(r"\bwhat should i wear\b|\boutfit\b", lower):
        return "wardrobe_advisor", {}
    if re.search(r"\bplants?\b", lower) and any(k in lower for k in ("water", "check")):
        return "plant_carer", {"action": "check"}
    if re.search(r"\bpet\s+care\b", lower):
        return "pet_carer", {"action": "list"}
    if re.search(r"\bcar\s+care\b", lower):
        return "car_care_reminder", {"action": "check"}
    if re.search(r"\bhome\s+maintenance\b", lower):
        return "home_maintenance_reminder", {"action": "check"}
    m = re.search(r"find\s+(?:the\s+)?manual\s+for\s+(?:my\s+)?(?P<dev>.+)$", text, re.I)
    if m:
        return "manual_finder", {"action": "find", "device": m.group("dev").strip(" .?")}
    m = re.search(r"batch\s+(?:my\s+)?errands[:\s]+(?P<e>.+)$", text, re.I)
    if m:
        errands = split_items(m.group("e"))
        if errands:
            return "errand_batcher", {"errands": errands}

    # ── 10. UTILITIES (0061-0063, 0065-0071, 0073-0078, 0094-0095) ────────────
    m = re.search(r"pros\s+and\s+cons\s+(?:of|for)\s+(?P<t>.+)$", text, re.I)
    if m:
        return "pros_cons_weigher", {"topic": m.group("t").strip(" .?")}
    if re.search(r"\bflip a coin\b", lower):
        return "random_picker", {"mode": "coin"}
    if re.search(r"\broll a die|roll dice\b", lower):
        return "random_picker", {"mode": "dice"}
    if re.search(r"\bdaily quote\b", lower):
        return "daily_quote", {}
    if re.search(r"\b(?:daily tip|today's tip)\b", lower):
        return "daily_tip", {}
    if re.search(r"\bword of the day\b", lower):
        return "word_of_the_day", {}
    if re.search(r"\bpolitely\b|\betiquette\b", lower):
        return "etiquette_advisor", {"situation": text}
    m = re.search(r"how do you pronounce (?P<w>.+)$", text, re.I)
    if m:
        return "name_pronouncer", {"word": m.group("w").strip(" .?")}
    m = re.search(r"how do you spell (?P<w>.+)$", text, re.I)
    if m:
        return "spelling_helper", {"word": m.group("w").strip(" .?")}
    m = re.search(r"^(?:define|definition of)\s+(?P<w>[A-Za-z-]+)$", text, re.I)
    if m:
        return "dictionary_lookup", {"word": m.group("w").strip()}
    m = re.search(r"(?:synonyms|antonyms)\s+for\s+(?P<w>[A-Za-z-]+)$", text, re.I)
    if m:
        return "thesaurus_lookup", {"word": m.group("w").strip()}

    m = re.search(r"^convert\s+(?P<val>-?\d+(?:\.\d+)?)\s+(?P<src>[A-Za-z]+)\s+to\s+(?P<dst>[A-Za-z]+)$", text, re.I)
    if m:
        val = float(m.group("val"))
        src_raw, dst_raw = m.group("src"), m.group("dst")
        if src_raw.upper() in _CURRENCIES and dst_raw.upper() in _CURRENCIES:
            return "currency_converter", {
                "amount": val,
                "from_currency": src_raw.upper(),
                "to_currency": dst_raw.upper(),
            }
        src_u, dst_u = _normalize_unit(src_raw), _normalize_unit(dst_raw)
        if src_u in {"c", "f"} and dst_u in {"c", "f"}:
            return "convert_kitchen_units", {"value": val, "from_unit": src_raw, "to_unit": dst_raw}
        return "unit_converter", {"value": val, "from_unit": src_u, "to_unit": dst_u}

    m = re.search(r"meeting time between (?P<a>\S+) and (?P<b>\S+)", text, re.I)
    if m:
        return "timezone_meeting_planner", {"timezones": [m.group("a").strip(" ,.?"), m.group("b").strip(" ,.?")]}

    m = re.search(r"^(?:calculate|compute|what is)\s+(?P<expr>-?\d+(?:\.\d+)?\s*(?:%|percent)\s+of\s+-?\d+(?:\.\d+)?|[0-9+\-*/().^\s]+)$", text, re.I)
    if m:
        expr = m.group("expr").strip()
        if any(op in expr for op in ("+", "-", "*", "/", "^", "%", "percent")):
            return "voice_calculator", {"expression": expr}

    m = re.search(r"days between (\d{4}-\d{2}-\d{2}) and (\d{4}-\d{2}-\d{2})", lower)
    if m:
        return "date_calculator", {"start_date": m.group(1), "end_date": m.group(2)}

    m = re.search(r"calculate age from (\d{4}-\d{2}-\d{2})", lower)
    if m:
        return "age_calculator", {"birth_date": m.group(1)}

    m = re.search(
        r"split\s+(?:a\s+)?\$?(?P<bill>\d+(?:\.\d+)?)\s+bill\s+(?P<ways>\d+)\s+ways(?:\s+with\s+(?P<tip>\d+(?:\.\d+)?)\s*(?:%|percent)\s+tip)?",
        lower,
    )
    if m:
        args = {"bill_amount": float(m.group("bill")), "split_ways": int(m.group("ways"))}
        if m.group("tip"):
            args["tip_percent"] = float(m.group("tip"))
        return "tip_calculator", args

    m = re.search(r"(?:public\s+)?holidays(?:\s+for\s+(?P<country>[A-Za-z]{2}))?", lower)
    if m:
        args = {}
        if m.group("country"):
            args["country"] = m.group("country").upper()
        return "holiday_checker", args

    # ── 11. PRIVACY (0098-0100) ───────────────────────────────────────────────
    if re.search(r"\bguest\s+wi-?fi\b", lower):
        return "guest_wifi_helper", {"action": "share"}
    if re.search(r"\b(?:current|active)\s+profile\b|\bwho is the current profile\b", lower):
        return "voice_profile_manager", {"action": "current"}
    if re.search(r"\bprivacy\s+switch\b|\bstop\s+listening\b", lower):
        if "resume" in lower or "off" in lower:
            return "privacy_switch", {"action": "resume"}
        if "status" in lower:
            return "privacy_switch", {"action": "status"}
        return "privacy_switch", {"action": "stop"}

    return None


def parse_local_tool_intent(
    command: str,
    registry: PluginRegistry,
) -> tuple[str, dict[str, Any]] | None:
    """Match an everyday utterance locally and validate against the live registry."""
    if not command or not command.strip():
        return None
    candidate = _match_rule(command)
    if candidate is None:
        return None
    tool_name, arguments = candidate
    spec = registry.get(tool_name)
    if spec is None or not spec.enabled or registry.kill_switch:
        return None
    try:
        validated = validate_arguments(spec.parameters, arguments)
    except ToolError:
        return None
    return tool_name, validated
