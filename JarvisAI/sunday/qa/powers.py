"""Live QA audit harness for Section 1 abilities (0001-0100).

Runs realistic user phrases through Sunday's real routing pipeline
(`sunday.core.runtime._process_user_command`), verifies concrete side effects
(SQLite rows, JSON state, scheduler jobs, Windows actions, network APIs), and
writes `docs/POWERS_STATUS.md`.
"""

from __future__ import annotations

import argparse
from dataclasses import dataclass
from datetime import date, datetime, timedelta
import json
import os
from pathlib import Path
import sqlite3
import tempfile
import time
from typing import Any, Callable
from unittest.mock import patch

from sunday.plugins.catalog import parse_catalog
from sunday.plugins.loader import PluginManager
from sunday.plugins.scheduler import JobScheduler


BASE_DIR = Path(__file__).resolve().parents[2]
REPORT_PATH = BASE_DIR / "docs" / "POWERS_STATUS.md"

STATUS_WORKING = "WORKING"
STATUS_NEEDS_SETUP = "NEEDS SETUP"
STATUS_NEEDS_HARDWARE = "NEEDS HARDWARE"
STATUS_NOT_POSSIBLE_FREE = "NOT POSSIBLE FREE"
STATUS_BROKEN = "BROKEN"


@dataclass
class AuditSpec:
    ability_id: str
    plugin_id: str
    tool_name: str
    phrase: str
    check: Callable[[dict[str, Any]], tuple[str, str, str]]
    setup: Callable[[dict[str, Any]], None] | None = None
    confirmation_source: str = "text"
    confirm_yes: bool = False


def _find_db(storage_root: Path, plugin_id: str, filename: str) -> Path | None:
    candidates = [
        storage_root / plugin_id / "profiles" / "default" / filename,
        storage_root / plugin_id / filename,
    ]
    for path in candidates:
        if path.is_file():
            return path
    return None


def _read_json_state(storage_root: Path, plugin_id: str, filename: str) -> dict[str, Any] | None:
    path = _find_db(storage_root, plugin_id, filename)
    if path is None:
        return None
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None


def _query_sqlite(
    storage_root: Path,
    plugin_id: str,
    filename: str,
    sql: str,
    params: tuple[Any, ...] = (),
) -> list[dict[str, Any]]:
    path = _find_db(storage_root, plugin_id, filename)
    if path is None:
        return []
    conn = sqlite3.connect(path)
    conn.row_factory = sqlite3.Row
    try:
        return [dict(r) for r in conn.execute(sql, params).fetchall()]
    except sqlite3.Error:
        return []
    finally:
        conn.close()


def _routed_tool(ctx: dict[str, Any], expected_tool: str) -> tuple[bool, dict[str, Any] | None]:
    events = ctx["new_activity"]
    match = next((e for e in events if e.get("tool") == expected_tool), None)
    return (match is not None and bool(match.get("ok"))), match


def _check_tool_and_db(
    expected_tool: str,
    plugin_id: str,
    db_file: str,
    sql: str,
    missing_reason: str,
    *,
    sql_params: tuple[Any, ...] = (),
    min_rows: int = 1,
    require_job: bool = False,
) -> Callable[[dict[str, Any]], tuple[str, str, str]]:
    def _check(ctx: dict[str, Any]) -> tuple[str, str, str]:
        ok, entry = _routed_tool(ctx, expected_tool)
        if not ok:
            spoken = ctx["spoken_text"] or ctx["display_text"] or "(no reply)"
            called = [e.get("tool") for e in ctx["new_activity"]]
            return (
                STATUS_BROKEN,
                f"routed_tools={called or 'none'}; reply={spoken[:80]}",
                f"Routing did not execute {expected_tool}.",
            )
        rows = _query_sqlite(ctx["storage_dir"], plugin_id, db_file, sql, sql_params)
        if len(rows) < min_rows:
            return (
                STATUS_BROKEN,
                f"tool={expected_tool} ran but DB rows={len(rows)}",
                missing_reason,
            )
        if require_job:
            jobs = ctx["manager"].scheduler.list_jobs(plugin_id)
            if not jobs:
                return (
                    STATUS_BROKEN,
                    f"DB rows={len(rows)} but scheduler jobs=0",
                    "Background job was not scheduled.",
                )
            return (
                STATUS_WORKING,
                f"tool={expected_tool}, db_rows={len(rows)}, scheduled_jobs={len(jobs)}",
                "",
            )
        return (
            STATUS_WORKING,
            f"tool={expected_tool}, db_rows={len(rows)}",
            "",
        )

    return _check


def _check_tool_and_json(
    expected_tool: str,
    plugin_id: str,
    json_file: str,
    predicate: Callable[[dict[str, Any]], bool],
    missing_reason: str,
) -> Callable[[dict[str, Any]], tuple[str, str, str]]:
    def _check(ctx: dict[str, Any]) -> tuple[str, str, str]:
        ok, _entry = _routed_tool(ctx, expected_tool)
        if not ok:
            spoken = ctx["spoken_text"] or ctx["display_text"] or "(no reply)"
            called = [e.get("tool") for e in ctx["new_activity"]]
            return (
                STATUS_BROKEN,
                f"routed_tools={called or 'none'}; reply={spoken[:80]}",
                f"Routing did not execute {expected_tool}.",
            )
        state = _read_json_state(ctx["storage_dir"], plugin_id, json_file)
        if not state or not predicate(state):
            return (
                STATUS_BROKEN,
                f"tool={expected_tool} ran but {json_file} check failed",
                missing_reason,
            )
        return (
            STATUS_WORKING,
            f"tool={expected_tool}, verified {json_file}",
            "",
        )

    return _check


def _check_tool_output(
    expected_tool: str,
    substring: str | None = None,
    *,
    any_of: tuple[str, ...] = (),
    status_override: str | None = None,
    override_reason: str = "",
) -> Callable[[dict[str, Any]], tuple[str, str, str]]:
    def _check(ctx: dict[str, Any]) -> tuple[str, str, str]:
        ok, _entry = _routed_tool(ctx, expected_tool)
        if not ok:
            spoken = ctx["spoken_text"] or ctx["display_text"] or "(no reply)"
            called = [e.get("tool") for e in ctx["new_activity"]]
            return (
                STATUS_BROKEN,
                f"routed_tools={called or 'none'}; reply={spoken[:80]}",
                f"Routing did not execute {expected_tool}.",
            )
        combined = f"{ctx['spoken_text']} {ctx['display_text']}".strip()
        if substring and substring.casefold() not in combined.casefold():
            return (
                STATUS_BROKEN,
                f"tool={expected_tool} output={combined[:80]}",
                f"Expected '{substring}' in tool output.",
            )
        if any_of and not any(tok.casefold() in combined.casefold() for tok in any_of):
            return (
                STATUS_BROKEN,
                f"tool={expected_tool} output={combined[:80]}",
                f"Expected one of {any_of} in tool output.",
            )
        if status_override:
            return status_override, f"tool={expected_tool} ran: {combined[:70]}", override_reason
        return STATUS_WORKING, f"tool={expected_tool} output={combined[:70]}", ""

    return _check


def _check_password_manager(ctx: dict[str, Any]) -> tuple[str, str, str]:
    """0043: a missing password manager is NEEDS SETUP, not BROKEN."""
    combined = f"{ctx['spoken_text']} {ctx['display_text']}".strip()
    if "not installed" in combined.casefold() or "needs setup" in combined.casefold():
        return STATUS_NEEDS_SETUP, f"reply={combined[:80]}", "Password manager app is not installed on this PC."
    return _check_tool_output("open_password_manager", "password")(ctx)


def _check_0001_assistant(ctx: dict[str, Any]) -> tuple[str, str, str]:
    reply = (ctx["display_text"] or ctx["spoken_text"] or "").strip()
    if "tokyo" in reply.casefold() and "sorry, i didn't get a reply" not in reply.casefold():
        return STATUS_WORKING, f"reply={reply[:70]}", ""
    return STATUS_BROKEN, f"reply={reply[:80]}", "Assistant did not answer everyday question accurately."


def _setup_reschedule(ctx: dict[str, Any]) -> None:
    tomorrow = (date.today() + timedelta(days=1)).isoformat()
    ctx["manager"].registry.run(
        "create_calendar_event",
        {"title": "Project Review", "start_iso": f"{tomorrow}T10:00:00"},
    )


def _setup_clashes(ctx: dict[str, Any]) -> None:
    tomorrow = (date.today() + timedelta(days=1)).isoformat()
    ctx["manager"].registry.run(
        "create_calendar_event",
        {"title": "Overlap A", "start_iso": f"{tomorrow}T14:00:00", "duration_minutes": 60},
    )
    ctx["manager"].registry.run(
        "create_calendar_event",
        {"title": "Overlap B", "start_iso": f"{tomorrow}T14:30:00", "duration_minutes": 60},
    )


def _setup_snooze(ctx: dict[str, Any]) -> None:
    ctx["manager"].registry.run(
        "set_time_reminder",
        {"message": "QA test reminder", "in_minutes": 5},
    )


def _setup_task_item(ctx: dict[str, Any]) -> None:
    today = date.today().isoformat()
    ctx["manager"].registry.run(
        "manage_todo",
        {"action": "add", "title": "Submit expense report", "priority": "high", "due_date": today},
    )
    ctx["manager"].registry.run(
        "manage_todo",
        {"action": "add", "title": "Clean desk", "priority": "low", "due_date": today},
    )


def _setup_note_item(ctx: dict[str, Any]) -> None:
    ctx["manager"].registry.run(
        "take_voice_note",
        {"title": "Project Alpha", "content": "Um like remember to basically call Sam and also buy cables"},
    )


def _setup_memory_lane(ctx: dict[str, Any]) -> None:
    last_year = date.today().replace(year=date.today().year - 1).isoformat()
    ctx["manager"].registry.run(
        "journal_entry",
        {"action": "write", "entry": "Visited the botanical gardens.", "entry_date": last_year},
    )


def _setup_routine(ctx: dict[str, Any]) -> None:
    ctx["manager"].registry.run(
        "run_routine",
        {"action": "save", "name": "good morning", "steps": ["Read briefing", "Check calendar"]},
    )


def _setup_goal(ctx: dict[str, Any]) -> None:
    ctx["manager"].registry.run("manage_goals", {"action": "add", "title": "Run 5K", "percent": 40})


def _setup_habit(ctx: dict[str, Any]) -> None:
    ctx["manager"].registry.run("track_habit", {"action": "add", "name": "Read 20 pages"})


def _setup_relationship(ctx: dict[str, Any]) -> None:
    ctx["manager"].registry.run(
        "relationship_memory",
        {"action": "save", "person": "Sam", "relation": "college roommate"},
    )


def _setup_forget_fact(ctx: dict[str, Any]) -> None:
    ctx["manager"].registry.run(
        "fact_memory",
        {"action": "save", "key": "locker code", "value": "4829"},
    )


def _setup_item_location(ctx: dict[str, Any]) -> None:
    ctx["manager"].registry.run(
        "item_location_memory",
        {"action": "save", "item": "keys", "location": "on the hallway hook"},
    )


def _setup_document_expiry(ctx: dict[str, Any]) -> None:
    soon = (date.today() + timedelta(days=10)).isoformat()
    ctx["manager"].registry.run(
        "document_expiry_keeper",
        {"action": "add", "doc_name": "Passport", "expiry_date": soon, "lead_days": 30},
    )


def _setup_deadline(ctx: dict[str, Any]) -> None:
    soon = (date.today() + timedelta(days=14)).isoformat()
    ctx["manager"].registry.run(
        "deadline_countdown",
        {"action": "set", "title": "Tax filing", "target_date": soon},
    )


def _setup_rsvp(ctx: dict[str, Any]) -> None:
    ctx["manager"].registry.run(
        "send_invitation",
        {"event_title": "Summer BBQ", "guests": ["Alice", "Bob"]},
    )


def _setup_meal_plan(ctx: dict[str, Any]) -> None:
    ctx["manager"].registry.run("plan_weekly_meals", {"favorites": ["omelette", "vegetable pasta"]})


def _setup_recipe(ctx: dict[str, Any]) -> None:
    ctx["manager"].registry.run(
        "read_recipe_step",
        {"action": "load", "title": "Omelette", "steps": ["Whisk eggs", "Cook in butter"]},
    )


def _setup_cleaning(ctx: dict[str, Any]) -> None:
    ctx["manager"].registry.run(
        "cleaning_planner",
        {"action": "setup", "chores": ["Dishes", "Vacuum"], "members": ["Alex", "Sam"]},
    )


def _setup_move(ctx: dict[str, Any]) -> None:
    ctx["manager"].registry.run("move_planner", {"action": "init"})


def _setup_plant(ctx: dict[str, Any]) -> None:
    ctx["manager"].registry.run("plant_carer", {"action": "add", "plant": "Fern", "interval_days": 3})


def _setup_pet(ctx: dict[str, Any]) -> None:
    ctx["manager"].registry.run("pet_carer", {"action": "add", "pet_name": "Luna", "task": "Vet checkup"})


def _setup_car(ctx: dict[str, Any]) -> None:
    ctx["manager"].registry.run("car_care_reminder", {"action": "add", "item": "Oil change", "due_date": "2027-01-15"})


def _setup_home(ctx: dict[str, Any]) -> None:
    ctx["manager"].registry.run("home_maintenance_reminder", {"action": "add", "task": "Replace HVAC filter", "due_date": "2027-01-20"})


def _setup_manual(ctx: dict[str, Any]) -> None:
    ctx["manager"].registry.run(
        "manual_finder",
        {"action": "save", "device": "washing machine", "location": "C:/Manuals/washer.pdf"},
    )


def _setup_vault(ctx: dict[str, Any]) -> None:
    ctx["manager"].registry.run(
        "document_vault",
        {"action": "store", "doc_name": "InsuranceCard", "content": "Policy-991", "passphrase": "test-passphrase"},
    )


def _setup_family_calendar(ctx: dict[str, Any]) -> None:
    tomorrow = (date.today() + timedelta(days=1)).isoformat()
    ctx["manager"].registry.run(
        "manage_family_calendar",
        {"action": "add", "title": "Family dinner", "start_iso": f"{tomorrow}T19:00:00", "member": "Everyone"},
    )


def _setup_chore_points(ctx: dict[str, Any]) -> None:
    ctx["manager"].registry.run(
        "chore_reward_tracker",
        {"action": "award", "kid_name": "Maya", "chore": "Tidy room", "points": 20},
    )


def _setup_guest_wifi(ctx: dict[str, Any]) -> None:
    ctx["manager"].registry.run(
        "guest_wifi_helper",
        {"action": "set", "ssid": "SundayGuest", "password": "guest-pass-check"},
    )


def _setup_medicine(ctx: dict[str, Any]) -> None:
    ctx["manager"].registry.run(
        "medicine_reminder",
        {"action": "set", "medicine": "Vitamin D", "time_of_day": "08:00"},
    )


def _setup_birthday(ctx: dict[str, Any]) -> None:
    ctx["manager"].registry.run(
        "birthday_keeper",
        {"action": "add", "name": "Priya", "date_str": "12-30", "kind": "birthday"},
    )


def _setup_contact(ctx: dict[str, Any]) -> None:
    ctx["manager"].registry.run(
        "manage_contacts",
        {"action": "save", "name": "Rohan", "phone": "555-0142", "note": "hiking"},
    )


def _setup_alarm(ctx: dict[str, Any]) -> None:
    ctx["manager"].registry.run(
        "manage_alarm",
        {"action": "set", "time_str": "07:00", "label": "Morning"},
    )


def _setup_timer(ctx: dict[str, Any]) -> None:
    ctx["manager"].registry.run(
        "manage_timer",
        {"action": "start", "name": "pasta", "seconds": 300},
    )


def _setup_shopping(ctx: dict[str, Any]) -> None:
    ctx["manager"].registry.run(
        "manage_shopping_list",
        {"action": "add", "item": "Bread", "quantity": "1 loaf"},
    )


def build_audit_specs() -> list[AuditSpec]:
    tomorrow = (date.today() + timedelta(days=1)).isoformat()
    today_str = date.today().isoformat()
    return [
        AuditSpec("0001", "core", "chat_with_ai", "What is the capital of Japan?", _check_0001_assistant),
        AuditSpec("0002", "calendar", "create_calendar_event", f"Schedule team sync on {tomorrow} at 10:00", _check_tool_and_db("create_calendar_event", "calendar", "calendar_cache.db", "SELECT * FROM events WHERE title LIKE '%sync%'", "No event saved in calendar_cache.db.")),
        AuditSpec("0003", "calendar", "reschedule_meeting", f"Reschedule meeting Project Review to {tomorrow} at 15:00", _check_tool_and_db("reschedule_meeting", "calendar", "calendar_cache.db", "SELECT * FROM events WHERE start_iso LIKE '%T15:00%'", "Meeting start time not updated in calendar_cache.db."), setup=_setup_reschedule, confirmation_source="voice", confirm_yes=True),
        AuditSpec("0004", "calendar", "detect_calendar_clashes", f"Check my calendar for clashes on {tomorrow}", _check_tool_output("detect_calendar_clashes", "Overlap"), setup=_setup_clashes),
        AuditSpec("0005", "calendar", "find_free_slot", f"Find a free 30 minute slot on {today_str}", _check_tool_output("find_free_slot", "Free slot")),
        AuditSpec("0006", "reminders", "set_time_reminder", "Remind me in 5 minutes to call mom", _check_tool_and_db("set_time_reminder", "reminders", "reminders.db", "SELECT * FROM reminders WHERE kind='time' AND status='active'", "Time reminder not persisted.", require_job=True)),
        AuditSpec("0007", "reminders", "set_location_reminder", "Remind me when I arrive at home to take the keys", lambda ctx: _check_tool_output("set_location_reminder", "home", status_override=STATUS_NEEDS_HARDWARE, override_reason="Windows desktop lacks GPS/geofencing hardware for automatic arrival/departure triggers.")(ctx)),
        AuditSpec("0008", "reminders", "set_recurring_reminder", "Remind me daily at 09:00 to review my schedule", _check_tool_and_db("set_recurring_reminder", "reminders", "reminders.db", "SELECT * FROM reminders WHERE kind='recurring' AND status='active'", "Recurring reminder not persisted.", require_job=True)),
        AuditSpec("0009", "reminders", "snooze_reminder", "Snooze my reminder for 15 minutes", _check_tool_output("snooze_reminder", "Snoozed"), setup=_setup_snooze),
        AuditSpec("0010", "reminders", "manage_alarm", "List my alarms", _check_tool_output("manage_alarm", "Morning"), setup=_setup_alarm),
        AuditSpec("0011", "reminders", "gentle_wake_alarm", "Set a gentle wake alarm for 07:00", _check_tool_and_db("gentle_wake_alarm", "reminders", "reminders.db", "SELECT * FROM reminders WHERE kind='gentle_alarm' AND status='active'", "Gentle alarm not persisted.", require_job=True)),
        AuditSpec("0012", "reminders", "manage_timer", "List active timers", _check_tool_output("manage_timer", "pasta"), setup=_setup_timer),
        AuditSpec("0013", "reminders", "stopwatch_action", "Start stopwatch", _check_tool_and_db("stopwatch_action", "reminders", "reminders.db", "SELECT * FROM stopwatches WHERE running=1", "Stopwatch state not persisted.")),
        AuditSpec("0014", "tasks", "manage_todo", "Show my to do list", _check_tool_output("manage_todo", "Submit expense report"), setup=_setup_task_item),
        AuditSpec("0015", "tasks", "sort_tasks_by_priority", "Sort my tasks by priority", _check_tool_output("sort_tasks_by_priority", "[high]"), setup=_setup_task_item),
        AuditSpec("0016", "tasks", "break_down_task", "Break down my tax filing task", _check_tool_and_db("break_down_task", "tasks", "tasks.db", "SELECT * FROM tasks WHERE steps_json != '[]'", "Task steps not saved in tasks.db.")),
        AuditSpec("0017", "tasks", "read_due_today", "What tasks are due today?", _check_tool_output("read_due_today", "Submit expense report"), setup=_setup_task_item),
        AuditSpec("0018", "tasks", "roll_unfinished_tasks", "Roll unfinished tasks to tomorrow", _check_tool_output("roll_unfinished_tasks", "Rolled"), setup=_setup_task_item),
        AuditSpec("0019", "tasks", "manage_shopping_list", "Read my shopping list", _check_tool_output("manage_shopping_list", "Bread"), setup=_setup_shopping),
        AuditSpec("0020", "tasks", "note_restock", "We ran out of milk", _check_tool_and_db("note_restock", "tasks", "shared_lists.db", "SELECT * FROM shopping_items WHERE item_key='milk'", "Restock item not saved in shared_lists.db.")),
        AuditSpec("0021", "personal_notes", "take_voice_note", "Take a quick note: remember to renew gym membership", _check_tool_and_db("take_voice_note", "personal_notes", "notes_journal.db", "SELECT * FROM notes WHERE content LIKE '%gym%'", "Note not saved in notes_journal.db.")),
        AuditSpec("0022", "personal_notes", "search_notes", "Search my personal notes for Project Alpha", _check_tool_output("search_notes", "Project Alpha"), setup=_setup_note_item),
        AuditSpec("0023", "personal_notes", "clean_note", "Clean up my last note", _check_tool_output("clean_note", "Call Sam"), setup=_setup_note_item),
        AuditSpec("0024", "personal_notes", "journal_entry", "Give me today's journal prompt", _check_tool_output("journal_entry", "?")),
        AuditSpec("0025", "personal_notes", "memory_lane", "Show my memory lane for today", _check_tool_output("memory_lane", "botanical"), setup=_setup_memory_lane),
        AuditSpec("0026", "briefings", "morning_briefing", "Give me my morning briefing", _check_tool_output("morning_briefing", "Good morning")),
        AuditSpec("0027", "briefings", "evening_briefing", "Give me my evening briefing", _check_tool_output("evening_briefing", "Evening recap")),
        AuditSpec("0028", "briefings", "weekly_planner", "Plan my week around finishing report and exercise", _check_tool_and_json("weekly_planner", "briefings", "briefings_state.json", lambda s: bool(s.get("weekly_plan")), "Weekly plan not saved.")),
        AuditSpec("0029", "habits", "manage_goals", "Check my goals", _check_tool_output("manage_goals", "Run 5K"), setup=_setup_goal),
        AuditSpec("0030", "habits", "track_habit", "Check my habit streaks", _check_tool_output("track_habit", "Read 20 pages"), setup=_setup_habit),
        AuditSpec("0031", "habits", "pomodoro_timer", "Start a pomodoro session", _check_tool_and_db("pomodoro_timer", "habits", "habits.db", "SELECT * FROM pomodoro WHERE active=1", "Pomodoro state not saved in habits.db.")),
        AuditSpec("0032", "briefings", "distraction_blocker", "Start distraction blocker for 25 minutes", _check_tool_and_json("distraction_blocker", "briefings", "briefings_state.json", lambda s: bool(s.get("blocker", {}).get("active")), "Blocker state not persisted.")),
        AuditSpec("0033", "briefings", "run_routine", "Run my good morning routine", _check_tool_output("run_routine", "Read briefing"), setup=_setup_routine),
        AuditSpec("0034", "briefings", "start_work_mode", "Start work mode", _check_tool_output("start_work_mode", "Work Mode started")),
        AuditSpec("0035", "briefings", "bedtime_routine", "Start bedtime routine", _check_tool_output("bedtime_routine", "Bedtime routine started")),
        AuditSpec("0036", "memory", "birthday_keeper", "Check upcoming birthdays", _check_tool_output("birthday_keeper", "Priya"), setup=_setup_birthday),
        AuditSpec("0037", "memory", "gift_advisor", "Suggest a gift for Rohan", _check_tool_output("gift_advisor", "hiking"), setup=_setup_contact),
        AuditSpec("0038", "memory", "manage_contacts", "List my contacts", _check_tool_output("manage_contacts", "Rohan"), setup=_setup_contact),
        AuditSpec("0039", "memory", "relationship_memory", "How do I know Sam?", _check_tool_output("relationship_memory", "college roommate"), setup=_setup_relationship),
        AuditSpec("0040", "memory", "fact_memory", "List my remembered facts", _check_tool_output("fact_memory", "4829"), setup=_setup_forget_fact),
        AuditSpec("0041", "memory", "forget_memory", "Forget my locker code", _check_tool_output("forget_memory", "Forgot"), setup=_setup_forget_fact),
        AuditSpec("0042", "memory", "item_location_memory", "Where did I put my keys?", _check_tool_output("item_location_memory", "hallway hook"), setup=_setup_item_location),
        AuditSpec("0043", "memory", "open_password_manager", "Open my password manager", _check_password_manager),
        AuditSpec("0044", "memory", "document_expiry_keeper", "Check my document expiry dates", _check_tool_output("document_expiry_keeper", "Passport"), setup=_setup_document_expiry),
        AuditSpec("0045", "reminders", "set_bill_reminder", "Remind me about my electric bill due 2026-12-20", _check_tool_and_db("set_bill_reminder", "reminders", "reminders.db", "SELECT * FROM reminders WHERE kind='bill'", "Bill reminder not saved in reminders.db.", require_job=True)),
        AuditSpec("0046", "reminders", "set_trial_guard", "Watch my streaming free trial ending 2026-12-25", _check_tool_and_db("set_trial_guard", "reminders", "reminders.db", "SELECT * FROM reminders WHERE kind='trial'", "Free trial guard not saved in reminders.db.", require_job=True)),
        AuditSpec("0047", "reminders", "deadline_countdown", "Check my deadlines", _check_tool_output("deadline_countdown", "Tax filing"), setup=_setup_deadline),
        AuditSpec("0048", "briefings", "plan_party", "Plan a birthday party", _check_tool_and_json("plan_party", "briefings", "briefings_state.json", lambda s: bool(s.get("parties")), "Party plan not saved.")),
        AuditSpec("0049", "briefings", "send_invitation", "Send party invitations for Summer BBQ to Alice and Bob", _check_tool_and_json("send_invitation", "briefings", "briefings_state.json", lambda s: bool(s.get("invitations")), "Invitations not saved."), confirmation_source="voice", confirm_yes=True),
        AuditSpec("0050", "cooking", "plan_weekly_meals", "Plan my meals for the week", _check_tool_and_json("plan_weekly_meals", "cooking", "cooking_state.json", lambda s: len(s.get("meal_plan", {})) == 7, "Weekly meal plan not saved.")),
        AuditSpec("0051", "cooking", "build_grocery_list", "Build a grocery list from my meal plan", _check_tool_output("build_grocery_list", "pasta"), setup=_setup_meal_plan),
        AuditSpec("0052", "cooking", "read_recipe_step", "Read the next recipe step", _check_tool_output("read_recipe_step", "Cook in butter"), setup=_setup_recipe),
        AuditSpec("0053", "cooking", "scale_recipe", "Scale a 2-serving recipe of 100 g flour for 6 people", _check_tool_output("scale_recipe", "300")),
        AuditSpec("0054", "cooking", "fridge_chef", "What can I cook with eggs, spinach, and cheese?", _check_tool_output("fridge_chef", "Omelette")),
        AuditSpec("0055", "cooking", "convert_kitchen_units", "Convert 350 F to C", _check_tool_output("convert_kitchen_units", "176.67")),
        AuditSpec("0056", "household", "laundry_helper", "How do I remove a coffee stain?", _check_tool_output("laundry_helper", "cold water")),
        AuditSpec("0057", "household", "cleaning_planner", "Show this week's chore rotation", _check_tool_output("cleaning_planner", "Dishes"), setup=_setup_cleaning),
        AuditSpec("0058", "household", "packing_helper", "Build a packing list for a 4 day business trip to Berlin", _check_tool_output("packing_helper", "Laptop")),
        AuditSpec("0059", "household", "move_planner", "Check my house move checklist", _check_tool_output("move_planner", "Declutter"), setup=_setup_move),
        AuditSpec("0060", "household", "wardrobe_advisor", "What should I wear today?", _check_tool_output("wardrobe_advisor", "wear")),
        AuditSpec("0061", "utilities", "pros_cons_weigher", "Weigh pros and cons of remote work", _check_tool_output("pros_cons_weigher", "remote work")),
        AuditSpec("0062", "utilities", "random_picker", "Flip a coin", _check_tool_output("random_picker", any_of=("Heads", "Tails"))),
        AuditSpec("0063", "utilities", "daily_quote", "Give me a daily quote", _check_tool_output("daily_quote")),
        AuditSpec("0064", "briefings", "energy_planner", "Schedule my hard tasks code review and writing for peak energy", _check_tool_output("energy_planner", "09:00")),
        AuditSpec("0065", "utilities", "etiquette_advisor", "How do I politely decline an invite?", _check_tool_output("etiquette_advisor", "warmly")),
        AuditSpec("0066", "utilities", "name_pronouncer", "How do you pronounce Siobhan?", _check_tool_output("name_pronouncer", "shiv-AWN")),
        AuditSpec("0067", "utilities", "spelling_helper", "How do you spell rhythm?", _check_tool_output("spelling_helper", "R, H, Y, T, H, M")),
        AuditSpec("0068", "utilities", "dictionary_lookup", "Define serendipity", _check_tool_output("dictionary_lookup", "serendipity")),
        AuditSpec("0069", "utilities", "thesaurus_lookup", "Give me synonyms for concise", _check_tool_output("thesaurus_lookup", any_of=("brief", "succinct", "terse", "short"))),
        AuditSpec("0070", "utilities", "unit_converter", "Convert 10 km to miles", _check_tool_output("unit_converter", "6.2137")),
        AuditSpec("0071", "utilities", "currency_converter", "Convert 100 USD to EUR", _check_tool_output("currency_converter", "EUR")),
        AuditSpec("0072", "core", "get_time", "What time is it?", _check_tool_output("get_time", any_of=("AM", "PM"))),
        AuditSpec("0073", "utilities", "timezone_meeting_planner", "Find a meeting time between America/New_York and Asia/Kolkata", _check_tool_output("timezone_meeting_planner", "Asia/Kolkata")),
        AuditSpec("0074", "utilities", "voice_calculator", "Calculate 18 percent of 250", _check_tool_output("voice_calculator", "45")),
        AuditSpec("0075", "utilities", "date_calculator", "How many days between 2026-12-12 and 2027-01-01?", _check_tool_output("date_calculator", "20")),
        AuditSpec("0076", "utilities", "age_calculator", "Calculate age from 1995-05-12", _check_tool_output("age_calculator", "year(s)")),
        AuditSpec("0077", "utilities", "tip_calculator", "Split a 120 bill 3 ways with 15 percent tip", _check_tool_output("tip_calculator", "46.00")),
        AuditSpec("0078", "utilities", "holiday_checker", "Check public holidays for US", _check_tool_output("holiday_checker", "Christmas")),
        AuditSpec("0079", "briefings", "plan_anniversary", "Plan our anniversary for Maya on 2027-06-14", _check_tool_and_json("plan_anniversary", "briefings", "briefings_state.json", lambda s: bool(s.get("anniversaries")), "Anniversary plan not saved.")),
        AuditSpec("0080", "calendar", "import_calendar_ics", "Import calendar invite BEGIN:VEVENT SUMMARY:Dentist DTSTART:20270110T100000 END:VEVENT", _check_tool_and_db("import_calendar_ics", "calendar", "calendar_cache.db", "SELECT * FROM events WHERE title='Dentist'", "Imported ICS event not saved.")),
        AuditSpec("0081", "reminders", "set_pickup_reminder", "Remind me to pick up the parcel at 16:00", _check_tool_and_db("set_pickup_reminder", "reminders", "reminders.db", "SELECT * FROM reminders WHERE kind='pickup'", "Pickup reminder not saved.", require_job=True)),
        AuditSpec("0082", "health_reminders", "medicine_reminder", "List my medicine reminders", _check_tool_output("medicine_reminder", "Vitamin D"), setup=_setup_medicine),
        AuditSpec("0083", "health_reminders", "water_reminder", "Remind me to drink water every hour", _check_tool_and_db("water_reminder", "health_reminders", "health_reminders.db", "SELECT * FROM health_alerts WHERE kind='water' AND active=1", "Water reminder not saved.", require_job=True)),
        AuditSpec("0084", "health_reminders", "posture_reminder", "Start posture reminders", _check_tool_and_db("posture_reminder", "health_reminders", "health_reminders.db", "SELECT * FROM health_alerts WHERE kind='posture' AND active=1", "Posture reminder not saved.", require_job=True)),
        AuditSpec("0085", "health_reminders", "eye_care_reminder", "Start eye care reminders", _check_tool_and_db("eye_care_reminder", "health_reminders", "health_reminders.db", "SELECT * FROM health_alerts WHERE kind='eye care' AND active=1", "Eye care reminder not saved.", require_job=True)),
        AuditSpec("0086", "habits", "sleep_coach", "When should I sleep if I wake up at 06:30?", _check_tool_output("sleep_coach", "21:15")),
        AuditSpec("0087", "household", "plant_carer", "Check which plants need water", _check_tool_output("plant_carer", any_of=("Fern", "hydrated")), setup=_setup_plant),
        AuditSpec("0088", "household", "pet_carer", "Check my pet care reminders", _check_tool_output("pet_carer", "Luna"), setup=_setup_pet),
        AuditSpec("0089", "household", "car_care_reminder", "Check car care reminders", _check_tool_output("car_care_reminder", "Oil change"), setup=_setup_car),
        AuditSpec("0090", "household", "home_maintenance_reminder", "Check home maintenance reminders", _check_tool_output("home_maintenance_reminder", "HVAC"), setup=_setup_home),
        AuditSpec("0091", "household", "manual_finder", "Find the manual for my washing machine", _check_tool_output("manual_finder", "washer.pdf"), setup=_setup_manual),
        AuditSpec("0092", "memory", "document_vault", "List documents in my vault", _check_tool_output("document_vault", "InsuranceCard"), setup=_setup_vault),
        AuditSpec("0093", "household", "errand_batcher", "Batch my errands buy milk, buy medicine, drop parcel", _check_tool_output("errand_batcher", "grocery")),
        AuditSpec("0094", "utilities", "daily_tip", "Give me today's tip", _check_tool_output("daily_tip")),
        AuditSpec("0095", "utilities", "word_of_the_day", "What is the word of the day?", _check_tool_output("word_of_the_day", "Word of the day")),
        AuditSpec("0096", "calendar", "manage_family_calendar", "Show the family calendar", _check_tool_output("manage_family_calendar", "Family dinner"), setup=_setup_family_calendar),
        AuditSpec("0097", "tasks", "chore_reward_tracker", "Check Maya's chore points", _check_tool_output("chore_reward_tracker", "20"), setup=_setup_chore_points),
        AuditSpec("0098", "privacy", "guest_wifi_helper", "Share guest wifi", _check_tool_output("guest_wifi_helper", "SundayGuest"), setup=_setup_guest_wifi),
        AuditSpec("0099", "privacy", "voice_profile_manager", "Who is the current profile?", _check_tool_output("voice_profile_manager", "Default")),
        AuditSpec("0100", "privacy", "privacy_switch", "Turn on privacy switch", _check_tool_output("privacy_switch", "Privacy switch enabled")),
    ]


def _md_cell(value: str) -> str:
    return str(value or "").replace("|", "\\|").replace("\r", " ").replace("\n", " ").strip()


def run_audit(only_ids: set[str] | None = None, limit: int | None = None) -> tuple[list[dict[str, Any]], dict[str, int]]:
    from sunday.core import runtime

    catalog_items = {
        item.id_text: item
        for item in parse_catalog(BASE_DIR / "list.txt")
        if 1 <= item.id <= 100
    }
    specs = build_audit_specs()
    if only_ids:
        specs = [spec for spec in specs if spec.ability_id in only_ids]
    if limit is not None:
        specs = specs[:limit]

    results: list[dict[str, Any]] = []
    with tempfile.TemporaryDirectory(prefix="sunday_qa_") as tmp:
        tmp_root = Path(tmp)
        status_path = tmp_root / "status.json"
        event_path = tmp_root / "events.jsonl"
        chat_path = tmp_root / "chat_history.json"
        activity_path = tmp_root / "activity.json"
        jobs_path = tmp_root / "scheduled_jobs.json"
        storage_dir = tmp_root / "plugin_data"

        orig_pm = runtime.plugin_manager
        orig_registry = runtime.tool_registry
        orig_chat_file = runtime.chat_history_file
        orig_active_agent = runtime.active_agent_id
        orig_mic_muted = runtime.mic_muted

        qa_manager = PluginManager(
            BASE_DIR,
            context_options=orig_pm.context_options,
            start_scheduler=False,
        )
        qa_manager.storage_dir = storage_dir
        qa_manager.activity_path = activity_path
        qa_manager.scheduler.stop()
        qa_manager.scheduler = JobScheduler(
            jobs_path,
            qa_manager._execute_scheduled,
            start_worker=False,
        )
        qa_manager.reload()

        runtime.plugin_manager = qa_manager
        runtime.tool_registry = qa_manager.registry
        runtime.chat_history_file = str(chat_path)

        spoken_buf: list[tuple[str, str]] = []

        def fake_speak(text, display_text=None, agent_id=None):
            spoken_buf.append((str(text or ""), str(display_text or text or "")))
            return True

        try:
            with (
                patch.dict(os.environ, {"SUNDAY_STATUS_FILE": str(status_path), "SUNDAY_EVENT_FILE": str(event_path)}),
                patch.object(runtime, "speak", side_effect=fake_speak),
                patch.object(runtime, "play_ack_chime"),
            ):
                for idx, spec in enumerate(specs, 1):
                    # Reset isolated QA storage per item so tests do not interfere.
                    for child in list(storage_dir.glob("*")):
                        if child.is_dir():
                            import shutil
                            shutil.rmtree(child, ignore_errors=True)
                    if jobs_path.is_file():
                        jobs_path.unlink()
                    qa_manager.scheduler.jobs.clear()
                    qa_manager.registry.activity.clear()
                    chat_path.write_text("[]", encoding="utf-8")
                    runtime.active_agent_id = "sunday"
                    runtime.pending_confirmation = None
                    runtime.pending_agent_switch = None
                    runtime.agent_memories.clear()
                    runtime.mic_muted = False
                    spoken_buf.clear()

                    ctx: dict[str, Any] = {
                        "manager": qa_manager,
                        "storage_dir": storage_dir,
                        "new_activity": [],
                        "spoken_text": "",
                        "display_text": "",
                    }
                    if spec.setup is not None:
                        try:
                            spec.setup(ctx)
                        except Exception as err:
                            print(f"[{idx}/{len(specs)}] {spec.ability_id} setup failed: {err}")
                        qa_manager.registry.activity.clear()
                        spoken_buf.clear()

                    activity_before = len(qa_manager.registry.activity)
                    try:
                        runtime._process_user_command(spec.phrase, spec.confirmation_source)
                        if spec.confirm_yes and runtime.pending_confirmation is not None:
                            runtime._process_user_command("yes", spec.confirmation_source)
                    except Exception as exc:
                        status, evidence, missing = (
                            STATUS_BROKEN,
                            f"Exception: {exc}",
                            "Runtime crashed during routing/execution.",
                        )
                    else:
                        ctx["new_activity"] = qa_manager.registry.activity[activity_before:]
                        ctx["spoken_text"] = " ".join(s for s, _ in spoken_buf).strip()
                        ctx["display_text"] = "\n".join(d for _, d in spoken_buf if d).strip()
                        status, evidence, missing = spec.check(ctx)

                    cap = catalog_items[spec.ability_id]
                    row = {
                        "id": spec.ability_id,
                        "power": cap.title,
                        "plugin_tool": f"{spec.plugin_id}/{spec.tool_name}",
                        "phrase": spec.phrase,
                        "status": status,
                        "evidence": evidence,
                        "missing": missing,
                    }
                    results.append(row)
                    print(f"[{idx:03d}/{len(specs):03d}] {spec.ability_id} {cap.title}: {status} ({evidence[:70]})")
        finally:
            qa_manager.close()
            runtime.plugin_manager = orig_pm
            runtime.tool_registry = orig_registry
            runtime.chat_history_file = orig_chat_file
            runtime.active_agent_id = orig_active_agent
            runtime.mic_muted = orig_mic_muted

    counts = {
        STATUS_WORKING: 0,
        STATUS_NEEDS_SETUP: 0,
        STATUS_NEEDS_HARDWARE: 0,
        STATUS_NOT_POSSIBLE_FREE: 0,
        STATUS_BROKEN: 0,
    }
    for row in results:
        counts[row["status"]] = counts.get(row["status"], 0) + 1
    return results, counts


def write_report(results: list[dict[str, Any]], counts: dict[str, int], output_path: Path = REPORT_PATH) -> None:
    lines = [
        "# Section 1 Powers Status (0001–0100)",
        "",
        f"Generated: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}",
        "",
        "## Summary",
        "",
        f"- **WORKING:** {counts.get(STATUS_WORKING, 0)}",
        f"- **NEEDS SETUP:** {counts.get(STATUS_NEEDS_SETUP, 0)}",
        f"- **NEEDS HARDWARE:** {counts.get(STATUS_NEEDS_HARDWARE, 0)}",
        f"- **NOT POSSIBLE FREE:** {counts.get(STATUS_NOT_POSSIBLE_FREE, 0)}",
        f"- **BROKEN:** {counts.get(STATUS_BROKEN, 0)}",
        f"- **Total audited:** {len(results)}",
        "",
        "## Results",
        "",
        "| ID | Power | Plugin/tool | Example phrase | Status | Evidence | What's missing |",
        "| --- | --- | --- | --- | --- | --- | --- |",
    ]
    for row in results:
        lines.append(
            f"| {_md_cell(row['id'])} | {_md_cell(row['power'])} | `{_md_cell(row['plugin_tool'])}` | "
            f"{_md_cell(row['phrase'])} | **{row['status']}** | {_md_cell(row['evidence'])} | {_md_cell(row['missing'])} |"
        )
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def main() -> int:
    parser = argparse.ArgumentParser(description="Audit Section 1 powers (0001-0100) through Sunday routing.")
    parser.add_argument("--only", help="Comma-separated list IDs to run (e.g. 0001,0002,0014).")
    parser.add_argument("--limit", type=int, help="Run only the first N items.")
    args = parser.parse_args()

    only_ids = (
        {item.strip().zfill(4) for item in args.only.split(",") if item.strip()}
        if args.only
        else None
    )
    results, counts = run_audit(only_ids=only_ids, limit=args.limit)
    write_report(results, counts)
    print(f"\nWrote {REPORT_PATH}: {counts}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
