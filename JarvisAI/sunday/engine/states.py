"""Task and step state machines (doc 05 section 4).

Illegal transitions raise IllegalTransition. Terminal task states are
completed, failed and cancelled.
"""

from __future__ import annotations


class IllegalTransition(RuntimeError):
    """Raised when code tries to move a task or step along a forbidden edge."""


# ---- task states ---------------------------------------------------------

PLANNED = "planned"
RUNNING = "running"
AWAITING_APPROVAL = "awaiting_approval"
AWAITING_INPUT = "awaiting_input"
REPLANNING = "replanning"
BLOCKED = "blocked"
INTERRUPTED = "interrupted"
COMPLETED = "completed"
FAILED = "failed"
CANCELLED = "cancelled"

TERMINAL_TASK_STATES = frozenset({COMPLETED, FAILED, CANCELLED})
RESUMABLE_TASK_STATES = frozenset({BLOCKED, INTERRUPTED, AWAITING_INPUT})

TASK_TRANSITIONS: dict[str, frozenset[str]] = {
    PLANNED: frozenset({RUNNING, AWAITING_INPUT, CANCELLED, FAILED}),
    RUNNING: frozenset({
        AWAITING_APPROVAL, AWAITING_INPUT, REPLANNING, BLOCKED,
        INTERRUPTED, COMPLETED, FAILED, CANCELLED,
    }),
    AWAITING_APPROVAL: frozenset({RUNNING, BLOCKED, INTERRUPTED, FAILED, CANCELLED}),
    AWAITING_INPUT: frozenset({RUNNING, REPLANNING, INTERRUPTED, FAILED, CANCELLED}),
    REPLANNING: frozenset({RUNNING, AWAITING_INPUT, BLOCKED, FAILED, CANCELLED}),
    BLOCKED: frozenset({RUNNING, REPLANNING, FAILED, CANCELLED}),
    INTERRUPTED: frozenset({RUNNING, FAILED, CANCELLED}),
    COMPLETED: frozenset(),
    FAILED: frozenset(),
    CANCELLED: frozenset(),
}

# ---- step states ---------------------------------------------------------

STEP_PENDING = "pending"
STEP_RUNNING = "running"
STEP_AWAITING_APPROVAL = "awaiting_approval"
STEP_SUCCEEDED = "succeeded"
STEP_FAILED = "failed"
STEP_SKIPPED = "skipped"
STEP_DENIED = "denied"
STEP_CANCELLED = "cancelled"
# The process stopped while the step was running: its side effect may or may
# not have happened.
STEP_UNKNOWN = "unknown"

TERMINAL_STEP_STATES = frozenset({
    STEP_SUCCEEDED, STEP_FAILED, STEP_SKIPPED, STEP_DENIED, STEP_CANCELLED,
})

STEP_TRANSITIONS: dict[str, frozenset[str]] = {
    STEP_PENDING: frozenset({STEP_RUNNING, STEP_AWAITING_APPROVAL, STEP_SKIPPED, STEP_CANCELLED}),
    STEP_AWAITING_APPROVAL: frozenset({
        STEP_RUNNING, STEP_DENIED, STEP_CANCELLED, STEP_PENDING, STEP_SKIPPED,
    }),
    # running -> pending is a retry
    STEP_RUNNING: frozenset({
        STEP_SUCCEEDED, STEP_FAILED, STEP_PENDING, STEP_CANCELLED, STEP_UNKNOWN,
    }),
    STEP_UNKNOWN: frozenset({STEP_PENDING, STEP_FAILED, STEP_SKIPPED, STEP_CANCELLED}),
    # Replanning may replace a failed or denied step; the old row is kept as
    # history and marked skipped.
    STEP_FAILED: frozenset({STEP_SKIPPED}),
    # denied -> pending only when the user asks to continue the task, so the
    # approval is asked for again (never granted automatically).
    STEP_DENIED: frozenset({STEP_SKIPPED, STEP_PENDING}),
    STEP_SUCCEEDED: frozenset(),
    STEP_SKIPPED: frozenset(),
    STEP_CANCELLED: frozenset(),
}


def check_task_transition(current: str, new: str) -> None:
    if new not in TASK_TRANSITIONS.get(current, frozenset()):
        raise IllegalTransition(f"Task cannot move from {current!r} to {new!r}.")


def check_step_transition(current: str, new: str) -> None:
    if new not in STEP_TRANSITIONS.get(current, frozenset()):
        raise IllegalTransition(f"Step cannot move from {current!r} to {new!r}.")
