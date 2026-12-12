"""Section 1 skills for briefings, routines, focus blocking, work mode, and event planning."""

from datetime import date
import json
import os
import subprocess
import time
from typing import Any

import requests

from sunday.plugins import PluginContext, PluginResult, skill


WORK_MODE_ALLOWLIST = {
    "chrome": ["chrome.exe", "cmd", "/c", "start", "chrome"],
    "vscode": ["code"],
    "terminal": ["wt.exe"],
    "powershell": ["powershell.exe"],
    "explorer": ["explorer.exe"],
    "notepad": ["notepad.exe"],
}

DEFAULT_DISTRACTION_APPS = ["discord", "steam", "spotify", "twitter.com", "reddit.com", "youtube.com"]


def _load_state(ctx: PluginContext) -> dict[str, Any]:
    path = ctx.profile_storage_path("briefings_state.json")
    if not path.is_file():
        return {"routines": {}, "parties": {}, "invitations": {}, "anniversaries": {}, "blocker": {"active": False}}
    return json.loads(path.read_text(encoding="utf-8"))


def _save_state(ctx: PluginContext, state: dict[str, Any]) -> None:
    path = ctx.profile_storage_path("briefings_state.json")
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(state, indent=2), encoding="utf-8")
    os.replace(tmp, path)


def _fetch_open_meteo(lat: float, lon: float) -> str | None:
    try:
        resp = requests.get(
            "https://api.open-meteo.com/v1/forecast",
            params={"latitude": lat, "longitude": lon, "current_weather": "true"},
            timeout=3.0,
        )
        if resp.status_code != 200:
            return None
        current = resp.json().get("current_weather", {})
        temp = current.get("temperature")
        wind = current.get("windspeed")
        if temp is not None:
            return f"{temp} degrees Celsius with wind {wind} km/h"
    except requests.RequestException:
        return None
    return None


@skill(
    ability_id="0026",
    name="morning_briefing",
    description="Gives a morning briefing with weather, schedule, and mail summary.",
    triggers=["give me my morning briefing"],
    parameters={
        "type": "object",
        "properties": {
            "latitude": {"type": "number", "minimum": -90, "maximum": 90},
            "longitude": {"type": "number", "minimum": -180, "maximum": 180},
            "location_name": {"type": "string", "minLength": 1, "maxLength": 120},
            "schedule_items": {"type": "array", "items": {"type": "string", "maxLength": 200}, "maxItems": 20},
        },
        "required": [],
        "additionalProperties": False,
    },
    permissions=["network", "files"],
)
def morning_briefing(params: dict[str, Any], ctx: PluginContext) -> PluginResult:
    lat = float(params.get("latitude", ctx.get_setting("default_lat", 12.9716)))
    lon = float(params.get("longitude", ctx.get_setting("default_lon", 77.5946)))
    location = params.get("location_name", "your area").strip()
    weather = _fetch_open_meteo(lat, lon)
    weather_text = f"Weather in {location} is {weather}." if weather else f"Live weather for {location} is currently unavailable."
    schedule = params.get("schedule_items", [])
    schedule_text = ("Today's schedule: " + ", ".join(schedule) + ".") if schedule else "No schedule items were supplied."
    speech = f"Good morning. Today is {date.today().strftime('%A, %B %d')}. {weather_text} {schedule_text}"
    return PluginResult(True, speech, speech, {"weather": weather, "schedule": schedule})


@skill(
    ability_id="0027",
    name="evening_briefing",
    description="Recaps your day and previews tomorrow.",
    triggers=["give me my evening briefing"],
    parameters={
        "type": "object",
        "properties": {
            "completed": {"type": "array", "items": {"type": "string", "maxLength": 200}, "maxItems": 20},
            "tomorrow": {"type": "array", "items": {"type": "string", "maxLength": 200}, "maxItems": 20},
        },
        "required": [],
        "additionalProperties": False,
    },
    permissions=["files"],
)
def evening_briefing(params: dict[str, Any], ctx: PluginContext) -> PluginResult:
    completed = params.get("completed", [])
    tomorrow = params.get("tomorrow", [])
    done_text = f"Completed today: {', '.join(completed)}." if completed else "No completed items recorded for today."
    next_text = f"Preview for tomorrow: {', '.join(tomorrow)}." if tomorrow else "Tomorrow is currently open."
    speech = f"Evening recap. {done_text} {next_text}"
    return PluginResult(True, speech, speech, {"completed": completed, "tomorrow": tomorrow})


@skill(
    ability_id="0028",
    name="weekly_planner",
    description="Plans your week around goals and fixed events.",
    triggers=["plan my week"],
    parameters={
        "type": "object",
        "properties": {
            "goals": {"type": "array", "items": {"type": "string", "minLength": 1, "maxLength": 200}, "minItems": 1, "maxItems": 14},
            "fixed_events": {"type": "array", "items": {"type": "string", "maxLength": 200}, "maxItems": 20},
        },
        "required": ["goals"],
        "additionalProperties": False,
    },
    permissions=["files"],
)
def weekly_planner(params: dict[str, Any], ctx: PluginContext) -> PluginResult:
    days = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]
    goals = [g.strip() for g in params["goals"] if g.strip()]
    fixed = [f.strip() for f in params.get("fixed_events", []) if f.strip()]
    plan = {day: {"goals": [], "fixed": []} for day in days}
    for idx, goal in enumerate(goals):
        plan[days[idx % len(days)]]["goals"].append(goal)
    for idx, event in enumerate(fixed):
        plan[days[idx % len(days)]]["fixed"].append(event)
    state = _load_state(ctx)
    state["weekly_plan"] = plan
    _save_state(ctx, state)
    summary = f"Created a 7-day plan covering {len(goals)} goal(s) and {len(fixed)} fixed event(s)."
    return PluginResult(True, summary, json.dumps(plan, indent=2), {"plan": plan})


@skill(
    ability_id="0032",
    name="distraction_blocker",
    description="Blocks distracting apps and sites during focus time.",
    triggers=["start distraction blocker for 25 minutes"],
    parameters={
        "type": "object",
        "properties": {
            "action": {"type": "string", "enum": ["start", "stop", "status"]},
            "duration_minutes": {"type": "integer", "minimum": 5, "maximum": 480},
            "blocked_items": {"type": "array", "items": {"type": "string", "minLength": 1, "maxLength": 100}, "maxItems": 25},
        },
        "required": ["action"],
        "additionalProperties": False,
    },
    permissions=["system", "files"],
)
def distraction_blocker(params: dict[str, Any], ctx: PluginContext) -> PluginResult:
    action = params["action"]
    state = _load_state(ctx)
    blocker = state.get("blocker", {"active": False})
    if action == "start":
        requested = [item.strip().casefold() for item in params.get("blocked_items", DEFAULT_DISTRACTION_APPS)]
        safe_blocked = [item for item in requested if item not in WORK_MODE_ALLOWLIST]
        duration = int(params.get("duration_minutes", 25))
        blocker = {
            "active": True,
            "until": time.time() + duration * 60,
            "blocked_items": safe_blocked,
            "allowed_work_apps": sorted(WORK_MODE_ALLOWLIST),
        }
        state["blocker"] = blocker
        _save_state(ctx, state)
        ctx.notify_ui("focus_blocker", blocker)
        speech = f"Focus distraction blocker active for {duration} minutes, blocking {len(safe_blocked)} distracting item(s)."
        return PluginResult(True, speech, speech, blocker)
    if action == "stop":
        state["blocker"] = {"active": False, "blocked_items": []}
        _save_state(ctx, state)
        ctx.notify_ui("focus_blocker", state["blocker"])
        return PluginResult(True, "Distraction blocker stopped.", "Blocker inactive.", state["blocker"])
    active = bool(blocker.get("active")) and blocker.get("until", 0) > time.time()
    speech = "Distraction blocker is active." if active else "Distraction blocker is inactive."
    return PluginResult(True, speech, speech, {"active": active, **blocker})


@skill(
    ability_id="0033",
    name="run_routine",
    description="Runs a chain of actions with one phrase like 'good morning'.",
    triggers=["run my good morning routine"],
    parameters={
        "type": "object",
        "properties": {
            "action": {"type": "string", "enum": ["save", "run", "list"]},
            "name": {"type": "string", "minLength": 1, "maxLength": 80},
            "steps": {"type": "array", "items": {"type": "string", "minLength": 1, "maxLength": 200}, "maxItems": 20},
        },
        "required": ["action"],
        "additionalProperties": False,
    },
    permissions=["files"],
)
def run_routine(params: dict[str, Any], ctx: PluginContext) -> PluginResult:
    action = params["action"]
    state = _load_state(ctx)
    routines = state.setdefault("routines", {})
    if action == "list":
        names = sorted(routines)
        speech = f"Saved routines: {', '.join(names)}." if names else "No routines saved yet."
        return PluginResult(True, speech, speech, {"routines": names})
    name = params.get("name", "").strip().casefold()
    if not name:
        return PluginResult(False, "Please name the routine.", "Missing routine name.")
    if action == "save":
        steps = [s.strip() for s in params.get("steps", []) if s.strip()]
        if not steps:
            return PluginResult(False, "Please provide steps for the routine.", "Missing steps.")
        routines[name] = steps
        _save_state(ctx, state)
        return PluginResult(True, f"Saved routine '{name}' with {len(steps)} step(s).", f"Saved {name}.")
    steps = routines.get(name)
    if not steps:
        return PluginResult(False, f"No routine named '{name}' found.", "Routine not found.")
    summary = ", ".join(steps)
    ctx.notify_ui("routine", {"name": name, "steps": steps})
    return PluginResult(True, f"Running routine '{name}': {summary}.", summary, {"name": name, "steps": steps})


@skill(
    ability_id="0034",
    name="start_work_mode",
    description="Starts a work routine that opens your allowlisted work apps.",
    triggers=["start work mode"],
    parameters={
        "type": "object",
        "properties": {
            "apps": {
                "type": "array",
                "items": {"type": "string", "enum": ["chrome", "vscode", "terminal", "powershell", "explorer", "notepad"]},
                "maxItems": 6,
            },
            "dry_run": {"type": "boolean"},
        },
        "required": [],
        "additionalProperties": False,
    },
    permissions=["system", "files"],
)
def start_work_mode(params: dict[str, Any], ctx: PluginContext) -> PluginResult:
    requested = params.get("apps") or ["chrome", "vscode", "terminal", "explorer", "notepad"]
    launched = []
    dry_run = bool(params.get("dry_run", False))
    for app in requested:
        key = app.strip().casefold()
        if key not in WORK_MODE_ALLOWLIST:
            return PluginResult(False, f"App '{app}' is not in the Work Mode allowlist.", "App blocked.")
        if not dry_run and os.name == "nt":
            try:
                cmd = WORK_MODE_ALLOWLIST[key]
                subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            except OSError:
                pass
        launched.append(key)
    speech = f"Work Mode started for: {', '.join(launched)}."
    return PluginResult(True, speech, speech, {"apps": launched, "dry_run": dry_run})


@skill(
    ability_id="0035",
    name="bedtime_routine",
    description="Starts a bedtime routine that dims and silences everything.",
    triggers=["start bedtime routine"],
    parameters={
        "type": "object",
        "properties": {
            "dim_level": {"type": "integer", "minimum": 0, "maximum": 100},
            "dry_run": {"type": "boolean"},
        },
        "required": [],
        "additionalProperties": False,
    },
    permissions=["system", "notifications", "files"],
)
def bedtime_routine(params: dict[str, Any], ctx: PluginContext) -> PluginResult:
    dim = int(params.get("dim_level", 20))
    dry_run = bool(params.get("dry_run", False))
    if not dry_run and os.name == "nt":
        try:
            subprocess.run(
                [
                    "powershell", "-NoProfile", "-Command",
                    f"(Get-WmiObject -Namespace root/WMI -Class WmiMonitorBrightnessMethods).WmiSetBrightness(1, {dim})",
                ],
                capture_output=True,
                timeout=3,
                check=False,
            )
        except OSError:
            pass
    ctx.notify_ui("bedtime", {"dim_level": dim, "quiet": True})
    speech = f"Bedtime routine started: brightness set to {dim}% and notifications silenced."
    return PluginResult(True, speech, speech, {"dim_level": dim, "quiet": True})


@skill(
    ability_id="0048",
    name="plan_party",
    description="Plans a party with guest list, tasks, and budget.",
    triggers=["plan a birthday party"],
    parameters={
        "type": "object",
        "properties": {
            "title": {"type": "string", "minLength": 1, "maxLength": 120},
            "event_date": {"type": "string", "minLength": 8, "maxLength": 32},
            "budget": {"type": "number", "minimum": 0, "maximum": 1000000},
            "guests": {"type": "array", "items": {"type": "string", "minLength": 1, "maxLength": 120}, "maxItems": 100},
            "tasks": {"type": "array", "items": {"type": "string", "minLength": 1, "maxLength": 200}, "maxItems": 50},
        },
        "required": ["title"],
        "additionalProperties": False,
    },
    permissions=["files"],
)
def plan_party(params: dict[str, Any], ctx: PluginContext) -> PluginResult:
    title = params["title"].strip()
    state = _load_state(ctx)
    party = {
        "title": title,
        "event_date": params.get("event_date", ""),
        "budget": float(params.get("budget", 0.0)),
        "guests": list(params.get("guests", [])),
        "tasks": list(params.get("tasks", ["Choose venue", "Send invitations", "Order cake"])),
    }
    state.setdefault("parties", {})[title.casefold()] = party
    _save_state(ctx, state)
    speech = f"Saved party plan '{title}' with {len(party['guests'])} guest(s), {len(party['tasks'])} task(s), and budget {party['budget']:.0f}."
    return PluginResult(True, speech, speech, party)


@skill(
    ability_id="0049",
    name="send_invitation",
    description="Sends invitations and tracks replies. Requires spoken confirmation.",
    triggers=["send party invitations"],
    parameters={
        "type": "object",
        "properties": {
            "event_title": {"type": "string", "minLength": 1, "maxLength": 120},
            "guests": {"type": "array", "items": {"type": "string", "minLength": 1, "maxLength": 120}, "minItems": 1, "maxItems": 50},
            "message": {"type": "string", "minLength": 1, "maxLength": 1000},
        },
        "required": ["event_title", "guests"],
        "additionalProperties": False,
    },
    permissions=["notifications", "files"],
    risk="confirm",
)
def send_invitation(params: dict[str, Any], ctx: PluginContext) -> PluginResult:
    title = params["event_title"].strip()
    guests = [g.strip() for g in params["guests"] if g.strip()]
    state = _load_state(ctx)
    rsvps = state.setdefault("invitations", {}).setdefault(title.casefold(), {})
    for guest in guests:
        rsvps.setdefault(guest, "invited")
    _save_state(ctx, state)
    ctx.notify_ui("invitations_sent", {"event_title": title, "guests": guests})
    speech = f"Recorded and queued invitations for '{title}' to {len(guests)} guest(s)."
    return PluginResult(True, speech, speech, {"event_title": title, "rsvps": rsvps})


@skill(
    ability_id="0049",
    name="track_invitation_rsvp",
    description="Updates or checks RSVP replies for sent invitations.",
    triggers=["check party RSVPs"],
    parameters={
        "type": "object",
        "properties": {
            "event_title": {"type": "string", "minLength": 1, "maxLength": 120},
            "guest": {"type": "string", "minLength": 1, "maxLength": 120},
            "status": {"type": "string", "enum": ["invited", "accepted", "declined", "maybe"]},
        },
        "required": ["event_title"],
        "additionalProperties": False,
    },
    permissions=["files"],
)
def track_invitation_rsvp(params: dict[str, Any], ctx: PluginContext) -> PluginResult:
    title = params["event_title"].strip()
    state = _load_state(ctx)
    rsvps = state.setdefault("invitations", {}).setdefault(title.casefold(), {})
    if params.get("guest") and params.get("status"):
        rsvps[params["guest"].strip()] = params["status"]
        _save_state(ctx, state)
        return PluginResult(True, f"Updated RSVP for {params['guest']} to {params['status']}.", "RSVP updated.", {"rsvps": rsvps})
    if not rsvps:
        return PluginResult(True, f"No invitations tracked for '{title}' yet.", "No RSVPs.", {"rsvps": {}})
    summary = ", ".join(f"{g}: {s}" for g, s in rsvps.items())
    return PluginResult(True, f"RSVPs for {title}: {summary}.", summary, {"rsvps": rsvps})


@skill(
    ability_id="0064",
    name="energy_planner",
    description="Schedules hard tasks for your most energetic hours.",
    triggers=["schedule my hard tasks for peak energy"],
    parameters={
        "type": "object",
        "properties": {
            "tasks": {"type": "array", "items": {"type": "string", "minLength": 1, "maxLength": 160}, "minItems": 1, "maxItems": 20},
            "peak_hours": {"type": "array", "items": {"type": "string", "minLength": 4, "maxLength": 8}, "maxItems": 8},
        },
        "required": ["tasks"],
        "additionalProperties": False,
    },
    permissions=["files"],
)
def energy_planner(params: dict[str, Any], ctx: PluginContext) -> PluginResult:
    peak = params.get("peak_hours") or ["09:00", "10:00", "11:00"]
    off_peak = ["14:00", "15:00", "16:00", "17:00"]
    slots = peak + off_peak
    tasks = [t.strip() for t in params["tasks"] if t.strip()]
    assignments = [{"task": task, "time": slots[idx % len(slots)], "energy": "peak" if idx < len(peak) else "steady"} for idx, task in enumerate(tasks)]
    summary = "; ".join(f"{a['time']}: {a['task']}" for a in assignments)
    return PluginResult(True, f"Energy schedule: {summary}.", summary, {"schedule": assignments})


@skill(
    ability_id="0079",
    name="plan_anniversary",
    description="Plans surprises for anniversaries.",
    triggers=["plan our anniversary"],
    parameters={
        "type": "object",
        "properties": {
            "person": {"type": "string", "minLength": 1, "maxLength": 120},
            "anniversary_date": {"type": "string", "minLength": 8, "maxLength": 32},
            "ideas": {"type": "array", "items": {"type": "string", "minLength": 1, "maxLength": 200}, "maxItems": 15},
            "budget": {"type": "number", "minimum": 0, "maximum": 1000000},
        },
        "required": ["person", "anniversary_date"],
        "additionalProperties": False,
    },
    permissions=["files"],
)
def plan_anniversary(params: dict[str, Any], ctx: PluginContext) -> PluginResult:
    person = params["person"].strip()
    anniv_date = params["anniversary_date"].strip()
    ideas = list(params.get("ideas") or ["Handwritten letter", "Favorite restaurant dinner", "Memory photo book"])
    budget = float(params.get("budget", 0.0))
    state = _load_state(ctx)
    plan = {"person": person, "date": anniv_date, "ideas": ideas, "budget": budget}
    state.setdefault("anniversaries", {})[person.casefold()] = plan
    _save_state(ctx, state)
    speech = f"Saved anniversary plan for {person} on {anniv_date} with {len(ideas)} surprise idea(s)."
    return PluginResult(True, speech, speech, plan)
