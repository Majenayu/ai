"""Final task report, built only from stored step records (never from the
model's opinion): completed, skipped, failed with reason, remaining, what
changed, and what needs the user."""

from __future__ import annotations

from typing import Any

from . import states
from .store import TaskStore


def build_report(store: TaskStore, task_id: str) -> dict[str, Any]:
    task = store.get_task(task_id)
    if task is None:
        raise KeyError(task_id)
    steps = store.get_steps(task_id)
    results = store.get_results(task_id)
    approvals = store.get_approvals(task_id)
    report: dict[str, Any] = {
        "task_id": task_id,
        "goal": task["goal"],
        "state": task["state"],
        "reason": task["reason"],
        "completed": [],
        "failed": [],
        "skipped": [],
        "remaining": [],
        "changed": [],
        "needs_user": [],
        "tool_calls": task["tool_calls"],
        "replans": task["replans"],
    }
    for step in steps:
        item = {"step_id": step["step_id"], "tool": step["tool"], "reason": step["reason"]}
        result = results.get(step["step_id"])
        if step["state"] == states.STEP_SUCCEEDED:
            item["result"] = result["display"] if result else ""
            item["verified"] = result["verified"] if result else None
            report["completed"].append(item)
            if result:
                report["changed"].extend(result["changed"])
        elif step["state"] in {states.STEP_FAILED, states.STEP_DENIED}:
            report["failed"].append(item)
        elif step["state"] == states.STEP_SKIPPED:
            report["skipped"].append(item)
        else:
            report["remaining"].append(item)
    for approval in approvals:
        if approval["outcome"] in {None, "expired", "denied"}:
            report["needs_user"].append(
                f"Approval for '{approval['summary']}' was {approval['outcome'] or 'never answered'}."
            )
    if task["state"] == states.AWAITING_INPUT and task["questions"]:
        report["needs_user"].extend(task["questions"])
    if any(s["state"] == states.STEP_UNKNOWN or "may already have run" in s["reason"] for s in steps):
        report["needs_user"].append("Check whether an interrupted step already ran.")
    report["text"] = report_text(report)
    return report


def report_text(report: dict[str, Any]) -> str:
    """Short plain-language summary suitable for speaking."""
    state = report["state"]
    done = len(report["completed"])
    total = done + len(report["failed"]) + len(report["remaining"]) + len(
        [s for s in report["skipped"] if not s["reason"].startswith("replaced")]
    )
    parts = []
    if state == states.COMPLETED:
        parts.append(f"Done. All {done} step{'s' if done != 1 else ''} succeeded.")
    elif state == states.CANCELLED:
        parts.append(f"Cancelled after {done} of {total} steps.")
    elif state == states.AWAITING_INPUT:
        parts.append("I need more information before I can continue.")
    elif state in {states.BLOCKED, states.INTERRUPTED}:
        parts.append(f"Paused after {done} of {total} steps.")
    else:
        parts.append(f"I could not finish: {done} of {total} steps succeeded.")
    for item in report["completed"][:4]:
        if item.get("result"):
            parts.append(item["result"][:160].rstrip(".") + ".")
    for item in report["failed"][:2]:
        parts.append(f"{item['tool'].replace('_', ' ')} failed: {item['reason'][:140]}")
    if report["reason"] and state not in {states.COMPLETED}:
        parts.append(report["reason"][:200])
    for need in report["needs_user"][:2]:
        parts.append(need)
    return " ".join(part.strip() for part in parts if part.strip())
