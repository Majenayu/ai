"""Per-call risk classification and untrusted-content rules (doc 06).

Risk is computed per call, not only per tool:

* safe      - reads with no side effect; runs immediately.
* low       - a ``safe`` tool that writes local state (reminder, note,
              calendar entry). Runs, and is shown in the plan.
* confirm   - the tool's own risk is confirm, OR a low/safe write whose
              arguments carry text derived from untrusted content.
* dangerous - the tool's own risk is dangerous.

Untrusted content: results from tools that read email, the web, documents,
calendar invites or other external text. Any later step whose arguments
reference such a result is "tainted"; a tainted step that writes anything
needs an approval that shows where the value came from.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

SAFE, LOW, CONFIRM, DANGEROUS = "safe", "low", "confirm", "dangerous"
_ORDER = {SAFE: 0, LOW: 1, CONFIRM: 2, DANGEROUS: 3}

# Permissions that only read. Anything else is treated as a possible write.
READ_ONLY_PERMISSIONS = frozenset({
    "network", "email.read", "files.read", "calendar.read", "screen", "location",
})

# Tools whose output is external, untrusted text.
UNTRUSTED_PERMISSIONS = frozenset({
    "email", "email.read", "network", "browser", "files.read", "screen",
})
UNTRUSTED_TOOL_NAMES = frozenset({
    "import_calendar_ics", "list_emails", "read_email", "summarize_email",
    "search_web", "fetch_url",
})


@dataclass(frozen=True)
class StepRisk:
    level: str
    needs_approval: bool
    reasons: tuple[str, ...]


def max_level(*levels: str) -> str:
    return max(levels, key=lambda level: _ORDER[level])


def is_write(tool: Any) -> bool:
    return bool(set(tool.permissions) - READ_ONLY_PERMISSIONS) or tool.risk != "safe"


def produces_untrusted(tool: Any) -> bool:
    return tool.name in UNTRUSTED_TOOL_NAMES or bool(set(tool.permissions) & UNTRUSTED_PERMISSIONS)


def classify_step(tool: Any, *, tainted: bool) -> StepRisk:
    """Return the risk level and whether this exact call needs an approval."""
    reasons: list[str] = []
    if tool.risk == "dangerous":
        level = DANGEROUS
        reasons.append("the tool is marked dangerous")
    elif tool.risk == "confirm" or getattr(tool, "requires_confirmation", False):
        level = CONFIRM
        reasons.append("the tool needs confirmation")
    elif is_write(tool):
        level = LOW
    else:
        level = SAFE
    if tainted and level != SAFE:
        level = max_level(level, CONFIRM)
        reasons.append("its arguments come from untrusted content")
    return StepRisk(level, level in {CONFIRM, DANGEROUS}, tuple(reasons))
