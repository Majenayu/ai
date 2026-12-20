"""Fast path vs slow path (doc 05 section 3).

Explicit signals first. When unsure, prefer the fast path: the single-tool
flow either handles the request or asks a question.
"""

from __future__ import annotations

import re

_SEQUENCE = re.compile(
    r"\b(and then|then|after that|afterwards|once (?:that'?s|it'?s|you'?re) done|followed by|"
    r"and also|as well as)\b"
)
_ACTIONS = (
    "add", "book", "cancel", "check", "create", "draft", "email", "find", "list", "look",
    "make", "move", "note", "plan", "read", "remind", "reschedule", "save", "schedule",
    "search", "send", "set", "summarise", "summarize", "write", "turn", "open", "block",
)
_ACTION_RE = re.compile(r"\b(" + "|".join(_ACTIONS) + r")\b")
# "<action> ... and <action>" with a real second verb, e.g. "find a slot and add it".
_AND_ACTION = re.compile(r"\band (?:" + "|".join(_ACTIONS) + r")\b")
_FOR_EACH = re.compile(r"\b(for each|for every|each of|all of them|for anything|for all)\b")
_RESUME = re.compile(
    r"^(?:please )?(?:continue|resume|carry on|keep going)"
    r"(?: (?:what you were doing|the (?:last )?task|that task|where you left off))?$"
)
_CANCEL = re.compile(r"^(?:please )?(?:cancel|stop|abort)(?: (?:that|this|it|the task|the plan|everything))?$")


def needs_task_engine(text: str) -> bool:
    """True when the request clearly needs more than one tool step."""
    normalized = re.sub(r"\s+", " ", text.strip().lower())
    if len(normalized) < 12:
        return False
    verbs = _ACTION_RE.findall(normalized)
    if _SEQUENCE.search(normalized) and len(verbs) >= 2:
        return True
    if _AND_ACTION.search(normalized) and len(verbs) >= 2:
        return True
    if _FOR_EACH.search(normalized) and len(verbs) >= 2:
        return True
    return False


def is_resume_request(text: str) -> bool:
    return bool(_RESUME.match(text.strip().lower().rstrip(" .!?")))


def is_cancel_request(text: str) -> bool:
    return bool(_CANCEL.match(text.strip().lower().rstrip(" .!?")))
