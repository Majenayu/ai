"""Section 1 skills for tasks, shopping lists, and chore rewards."""

from datetime import date, timedelta
import json
import sqlite3
from contextlib import contextmanager
import time
from typing import Any
import uuid

from sunday.plugins import PluginContext, PluginResult, skill


_PRIORITY_ORDER = {"high": 0, "medium": 1, "low": 2}


@contextmanager
def _task_db(ctx: PluginContext):
    path = ctx.profile_storage_path("tasks.db")
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path)
    conn.row_factory = sqlite3.Row
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS tasks (
            id TEXT PRIMARY KEY,
            title TEXT NOT NULL,
            priority TEXT NOT NULL DEFAULT 'medium',
            due_date TEXT,
            steps_json TEXT NOT NULL DEFAULT '[]',
            completed INTEGER NOT NULL DEFAULT 0,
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


@contextmanager
def _shared_db(ctx: PluginContext):
    path = ctx.storage_path("shared_lists.db")
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path)
    conn.row_factory = sqlite3.Row
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS shopping_items (
            item_key TEXT PRIMARY KEY,
            item TEXT NOT NULL,
            quantity TEXT NOT NULL DEFAULT '1',
            added_by TEXT NOT NULL,
            created_at REAL NOT NULL
        )
        """
    )
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS chore_points (
            kid_key TEXT PRIMARY KEY,
            kid_name TEXT NOT NULL,
            points INTEGER NOT NULL DEFAULT 0,
            history_json TEXT NOT NULL DEFAULT '[]'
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
    ability_id="0014",
    name="manage_todo",
    description="Keeps a to-do list you edit by voice.",
    triggers=["show my to do list"],
    parameters={
        "type": "object",
        "properties": {
            "action": {"type": "string", "enum": ["add", "list", "complete", "delete"]},
            "title": {"type": "string", "minLength": 1, "maxLength": 200},
            "priority": {"type": "string", "enum": ["high", "medium", "low"]},
            "due_date": {"type": "string", "minLength": 8, "maxLength": 32},
            "task_id": {"type": "string", "minLength": 1, "maxLength": 64},
        },
        "required": ["action"],
        "additionalProperties": False,
    },
    permissions=["files"],
)
def manage_todo(params: dict[str, Any], ctx: PluginContext) -> PluginResult:
    action = params["action"]
    if action == "add":
        title = params.get("title", "").strip()
        if not title:
            return PluginResult(False, "Please provide a task title.", "Missing task title.")
        priority = params.get("priority", "medium")
        due_date = params.get("due_date")
        task_id = uuid.uuid4().hex[:10]
        with _task_db(ctx) as conn:
            conn.execute(
                "INSERT INTO tasks (id, title, priority, due_date, created_at) VALUES (?, ?, ?, ?, ?)",
                (task_id, title, priority, due_date, time.time()),
            )
        speech = f"Added {priority} priority task: {title}."
        return PluginResult(True, speech, speech, {"task_id": task_id})
    if action == "list":
        with _task_db(ctx) as conn:
            rows = conn.execute(
                "SELECT id, title, priority, due_date FROM tasks WHERE completed=0 ORDER BY created_at ASC"
            ).fetchall()
        if not rows:
            return PluginResult(True, "Your to-do list is empty.", "No open tasks.", {"tasks": []})
        tasks = [dict(row) for row in rows]
        summary = ", ".join(t["title"] for t in tasks)
        return PluginResult(True, f"Open tasks: {summary}.", summary, {"tasks": tasks})
    task_id = params.get("task_id")
    title = params.get("title")
    with _task_db(ctx) as conn:
        if task_id:
            row = conn.execute("SELECT id, title FROM tasks WHERE id=?", (task_id,)).fetchone()
        elif title:
            row = conn.execute(
                "SELECT id, title FROM tasks WHERE lower(title)=lower(?) AND completed=0",
                (title.strip(),),
            ).fetchone()
        else:
            row = None
        if row is None:
            return PluginResult(False, "Could not find that task.", "Task not found.")
        if action == "complete":
            conn.execute("UPDATE tasks SET completed=1 WHERE id=?", (row["id"],))
            return PluginResult(True, f"Completed task: {row['title']}.", f"Completed {row['title']}.")
        conn.execute("DELETE FROM tasks WHERE id=?", (row["id"],))
        return PluginResult(True, f"Deleted task: {row['title']}.", f"Deleted {row['title']}.")


@skill(
    ability_id="0015",
    name="sort_tasks_by_priority",
    description="Sorts tasks by priority and due date.",
    triggers=["sort my tasks by priority"],
    parameters={"type": "object", "properties": {}, "required": [], "additionalProperties": False},
    permissions=["files"],
)
def sort_tasks_by_priority(params: dict[str, Any], ctx: PluginContext) -> PluginResult:
    with _task_db(ctx) as conn:
        rows = conn.execute(
            "SELECT id, title, priority, due_date FROM tasks WHERE completed=0"
        ).fetchall()
    if not rows:
        return PluginResult(True, "No open tasks to sort.", "No open tasks.", {"tasks": []})
    tasks = sorted(
        [dict(row) for row in rows],
        key=lambda t: (_PRIORITY_ORDER.get(t["priority"], 1), t["due_date"] or "9999-12-31"),
    )
    summary = "; ".join(f"[{t['priority']}] {t['title']}" for t in tasks)
    return PluginResult(True, f"Prioritized tasks: {summary}.", summary, {"tasks": tasks})


@skill(
    ability_id="0016",
    name="break_down_task",
    description="Splits a big task into small steps.",
    triggers=["break down my tax filing task"],
    parameters={
        "type": "object",
        "properties": {
            "title": {"type": "string", "minLength": 1, "maxLength": 200},
            "steps": {
                "type": "array",
                "items": {"type": "string", "minLength": 1, "maxLength": 200},
                "minItems": 1,
                "maxItems": 15,
            },
        },
        "required": ["title"],
        "additionalProperties": False,
    },
    permissions=["files"],
)
def break_down_task(params: dict[str, Any], ctx: PluginContext) -> PluginResult:
    title = params["title"].strip()
    steps = params.get("steps") or [
        f"Define the outcome for {title}",
        f"Gather materials needed for {title}",
        f"Complete the first 15-minute block of {title}",
        f"Review and wrap up {title}",
    ]
    task_id = uuid.uuid4().hex[:10]
    with _task_db(ctx) as conn:
        existing = conn.execute(
            "SELECT id FROM tasks WHERE lower(title)=lower(?) AND completed=0", (title,)
        ).fetchone()
        if existing:
            task_id = existing["id"]
            conn.execute("UPDATE tasks SET steps_json=? WHERE id=?", (json.dumps(steps), task_id))
        else:
            conn.execute(
                "INSERT INTO tasks (id, title, priority, steps_json, created_at) VALUES (?, ?, 'medium', ?, ?)",
                (task_id, title, json.dumps(steps), time.time()),
            )
    text = "; ".join(f"{idx}. {step}" for idx, step in enumerate(steps, 1))
    return PluginResult(True, f"Steps for {title}: {text}.", text, {"task_id": task_id, "steps": steps})


@skill(
    ability_id="0017",
    name="read_due_today",
    description="Reads out what is due today.",
    triggers=["what tasks are due today"],
    parameters={
        "type": "object",
        "properties": {"today_date": {"type": "string", "minLength": 8, "maxLength": 32}},
        "required": [],
        "additionalProperties": False,
    },
    permissions=["files"],
)
def read_due_today(params: dict[str, Any], ctx: PluginContext) -> PluginResult:
    today = params.get("today_date") or date.today().isoformat()
    with _task_db(ctx) as conn:
        rows = conn.execute(
            "SELECT id, title, priority, due_date FROM tasks WHERE completed=0 AND due_date IS NOT NULL AND due_date <= ? ORDER BY due_date ASC",
            (today,),
        ).fetchall()
    if not rows:
        return PluginResult(True, "Nothing is due today.", "No tasks due today.", {"tasks": []})
    tasks = [dict(row) for row in rows]
    summary = ", ".join(t["title"] for t in tasks)
    return PluginResult(True, f"Due today: {summary}.", summary, {"tasks": tasks})


@skill(
    ability_id="0018",
    name="roll_unfinished_tasks",
    description="Moves unfinished tasks to tomorrow automatically.",
    triggers=["roll unfinished tasks to tomorrow"],
    parameters={
        "type": "object",
        "properties": {"today_date": {"type": "string", "minLength": 8, "maxLength": 32}},
        "required": [],
        "additionalProperties": False,
    },
    permissions=["files"],
)
def roll_unfinished_tasks(params: dict[str, Any], ctx: PluginContext) -> PluginResult:
    today_str = params.get("today_date") or date.today().isoformat()
    tomorrow_str = (date.fromisoformat(today_str) + timedelta(days=1)).isoformat()
    with _task_db(ctx) as conn:
        cur = conn.execute(
            "UPDATE tasks SET due_date=? WHERE completed=0 AND due_date IS NOT NULL AND due_date <= ?",
            (tomorrow_str, today_str),
        )
        moved = cur.rowcount
    speech = f"Rolled {moved} unfinished task(s) to {tomorrow_str}."
    return PluginResult(True, speech, speech, {"moved": moved, "new_due_date": tomorrow_str})


@skill(
    ability_id="0019",
    name="manage_shopping_list",
    description="Keeps a shared shopping list.",
    triggers=["read my shopping list"],
    parameters={
        "type": "object",
        "properties": {
            "action": {"type": "string", "enum": ["add", "list", "remove", "clear"]},
            "item": {"type": "string", "minLength": 1, "maxLength": 120},
            "quantity": {"type": "string", "minLength": 1, "maxLength": 40},
        },
        "required": ["action"],
        "additionalProperties": False,
    },
    permissions=["files"],
)
def manage_shopping_list(params: dict[str, Any], ctx: PluginContext) -> PluginResult:
    action = params["action"]
    with _shared_db(ctx) as conn:
        if action == "add":
            item = params.get("item", "").strip()
            if not item:
                return PluginResult(False, "Please name an item to add.", "Missing item.")
            qty = params.get("quantity", "1").strip()
            conn.execute(
                "INSERT OR REPLACE INTO shopping_items (item_key, item, quantity, added_by, created_at) "
                "VALUES (?, ?, ?, ?, ?)",
                (item.casefold(), item, qty, ctx.get_active_profile(), time.time()),
            )
            return PluginResult(True, f"Added {item} ({qty}) to the shopping list.", f"Added {item}.")
        if action == "list":
            rows = conn.execute("SELECT item, quantity FROM shopping_items ORDER BY created_at ASC").fetchall()
            if not rows:
                return PluginResult(True, "The shopping list is empty.", "Shopping list empty.", {"items": []})
            items = [dict(r) for r in rows]
            text = ", ".join(f"{i['item']} ({i['quantity']})" for i in items)
            return PluginResult(True, f"Shopping list: {text}.", text, {"items": items})
        if action == "remove":
            item = params.get("item", "").strip()
            cur = conn.execute("DELETE FROM shopping_items WHERE item_key=?", (item.casefold(),))
            if cur.rowcount == 0:
                return PluginResult(False, f"{item} is not on the shopping list.", "Item not found.")
            return PluginResult(True, f"Removed {item} from the shopping list.", f"Removed {item}.")
        conn.execute("DELETE FROM shopping_items")
        return PluginResult(True, "Cleared the shopping list.", "Shopping list cleared.")


@skill(
    ability_id="0020",
    name="note_restock",
    description="Adds items when you say you ran out of them.",
    triggers=["we ran out of milk"],
    parameters={
        "type": "object",
        "properties": {"item": {"type": "string", "minLength": 1, "maxLength": 120}},
        "required": ["item"],
        "additionalProperties": False,
    },
    permissions=["files"],
)
def note_restock(params: dict[str, Any], ctx: PluginContext) -> PluginResult:
    return manage_shopping_list({"action": "add", "item": params["item"], "quantity": "restock"}, ctx)


@skill(
    ability_id="0097",
    name="chore_reward_tracker",
    description="Gives kids points for finished chores.",
    triggers=["check Maya's chore points"],
    parameters={
        "type": "object",
        "properties": {
            "action": {"type": "string", "enum": ["award", "balance", "redeem"]},
            "kid_name": {"type": "string", "minLength": 1, "maxLength": 80},
            "chore": {"type": "string", "minLength": 1, "maxLength": 120},
            "points": {"type": "integer", "minimum": 1, "maximum": 1000},
        },
        "required": ["action", "kid_name"],
        "additionalProperties": False,
    },
    permissions=["files"],
)
def chore_reward_tracker(params: dict[str, Any], ctx: PluginContext) -> PluginResult:
    action = params["action"]
    kid_name = params["kid_name"].strip()
    kid_key = kid_name.casefold()
    with _shared_db(ctx) as conn:
        row = conn.execute("SELECT * FROM chore_points WHERE kid_key=?", (kid_key,)).fetchone()
        balance = row["points"] if row else 0
        history = json.loads(row["history_json"]) if row else []
        if action == "balance":
            speech = f"{kid_name} has {balance} chore point(s)."
            return PluginResult(True, speech, speech, {"kid": kid_name, "points": balance})
        pts = int(params.get("points", 10))
        if action == "award":
            chore = params.get("chore", "chore").strip()
            balance += pts
            history.append({"type": "award", "chore": chore, "points": pts, "at": time.time()})
            conn.execute(
                "INSERT OR REPLACE INTO chore_points (kid_key, kid_name, points, history_json) VALUES (?, ?, ?, ?)",
                (kid_key, kid_name, balance, json.dumps(history)),
            )
            speech = f"Awarded {pts} points to {kid_name} for {chore}. Total is now {balance}."
            return PluginResult(True, speech, speech, {"kid": kid_name, "points": balance})
        if pts > balance:
            return PluginResult(False, f"{kid_name} only has {balance} point(s).", "Insufficient points.")
        balance -= pts
        history.append({"type": "redeem", "points": pts, "at": time.time()})
        conn.execute(
            "INSERT OR REPLACE INTO chore_points (kid_key, kid_name, points, history_json) VALUES (?, ?, ?, ?)",
            (kid_key, kid_name, balance, json.dumps(history)),
        )
        speech = f"Redeemed {pts} points for {kid_name}. Remaining balance is {balance}."
        return PluginResult(True, speech, speech, {"kid": kid_name, "points": balance})
