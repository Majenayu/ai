"""Step-by-step plan executor (Phase 2 M2).

Runs a stored plan through the plugin registry one step at a time. After
every state change it checkpoints to the task store. All limits are
enforced here in code: steps, tool calls, retries, per-step timeout,
task wall clock, stored output size, replans and approval waits.

Rules that matter for safety:
* Arguments that reference earlier results are resolved from the store.
* A step whose arguments come from untrusted content and that writes
  anything needs a fresh approval for that exact call (policy.classify_step).
* Approval tokens go from the approval manager to this executor only.
* A step counts as succeeded only if the tool returned ok AND its verify
  hook (when it has one) passed.
* Only retryable failures are retried, and a step that may already have
  had its side effect is never repeated unless the tool is idempotent or
  only reads.
"""

from __future__ import annotations

import threading
import time
from typing import Any, Callable

from sunday.plugins.registry import ToolError, approval_summary
from sunday.security import policy

from . import states
from .plan import Limits, PlanStep, UnresolvedReference, iter_refs, ref_step_id, resolve_refs
from .store import TaskStore

TRANSIENT_ERRORS = (TimeoutError, ConnectionError)


class CancelToken:
    def __init__(self):
        self._event = threading.Event()
        self.reason = ""

    def cancel(self, reason: str = "cancelled") -> None:
        self.reason = reason
        self._event.set()

    @property
    def cancelled(self) -> bool:
        return self._event.is_set()

    def wait(self, seconds: float) -> bool:
        return self._event.wait(seconds)


class StepTimeout(TimeoutError):
    pass


# A replanner gets (task_id, failed_step_row, reason) and returns new
# PlanSteps for the remaining work, or None to give up.
Replanner = Callable[[str, dict[str, Any], str], "list[PlanStep] | None"]
# Approval callback: (task_id, step_row, approval_record, provenance) -> None.
ApprovalPrompt = Callable[[str, dict[str, Any], Any, str], None]


class Executor:
    def __init__(
        self,
        registry: Any,
        store: TaskStore,
        *,
        on_event: Callable[[str, str, dict[str, Any]], None] | None = None,
        on_approval_needed: ApprovalPrompt | None = None,
        replanner: Replanner | None = None,
        clock: Callable[[], float] = time.monotonic,
        poll_interval: float = 0.05,
    ):
        self.registry = registry
        self.store = store
        self.on_event = on_event or (lambda *_: None)
        self.on_approval_needed = on_approval_needed
        self.replanner = replanner
        self.clock = clock
        self.poll_interval = poll_interval

    # ---- public ----------------------------------------------------------

    def run(self, task_id: str, cancel: CancelToken | None = None,
            agent_scope: set[str] | None = None) -> dict[str, Any]:
        """Run the task until it is completed, failed, cancelled or blocked.

        Returns the final task row.
        """
        cancel = cancel or CancelToken()
        task = self.store.get_task(task_id)
        if task is None:
            raise KeyError(task_id)
        limits: Limits = task["limits"]
        if task["state"] in states.TERMINAL_TASK_STATES:
            return task
        self._task_state(task_id, states.RUNNING, "started")
        deadline = self.clock() + limits.task_timeout_s

        while True:
            step = self._next_step(task_id)
            if step is None:
                return self._finish(task_id)
            if cancel.cancelled:
                return self._cancel(task_id, cancel.reason)
            if self.clock() > deadline:
                return self._fail(task_id, step, "The task ran past its time limit.",
                                  step_state=states.STEP_SKIPPED if step["state"] == states.STEP_PENDING else None)
            outcome, reason = self._run_step(task_id, step, limits, cancel, deadline, agent_scope)
            if outcome == "succeeded":
                continue
            if outcome == "cancelled":
                return self._cancel(task_id, cancel.reason or reason)
            if outcome == "blocked":
                self._task_state(task_id, states.BLOCKED, reason)
                return self.store.get_task(task_id)
            if outcome == "limit":
                return self._fail(task_id, None, reason)
            # failed: try to replan within limits, otherwise fail the task.
            if self._try_replan(task_id, step, reason, limits):
                continue
            return self._fail(task_id, None, reason)

    # ---- one step --------------------------------------------------------

    def _run_step(self, task_id, step, limits, cancel, deadline, agent_scope):
        seq = step["seq"]
        tool = self.registry.get(step["tool"])
        if tool is None or not tool.enabled or getattr(self.registry, "kill_switch", False):
            self._step_state(task_id, seq, step["state"], states.STEP_SKIPPED if step["state"] == states.STEP_PENDING else states.STEP_FAILED,
                             "The tool is not available.")
            return "failed", f"Step {step['step_id']}: the tool {step['tool']} is not available."

        results = self.store.get_results(task_id)
        # Dependencies must have succeeded.
        done = self._succeeded_ids(task_id)
        missing = [dep for dep in step["depends_on"] if dep not in done]
        if missing:
            self._step_state(task_id, seq, step["state"], states.STEP_SKIPPED,
                             f"Depends on {', '.join(missing)}, which did not succeed.")
            return "failed", f"Step {step['step_id']} could not run because {', '.join(missing)} did not succeed."

        # A step interrupted mid-run may already have had its side effect.
        if step["state"] == states.STEP_UNKNOWN:
            if not (tool.idempotent or not policy.is_write(tool)):
                self._step_state(task_id, seq, step["state"], states.STEP_FAILED,
                                 "It may already have run before Sunday stopped, so it was not repeated.")
                return "blocked", (f"Step {step['step_id']} ({step['tool']}) may already have run "
                                   "before Sunday stopped. Check it yourself; I did not repeat it.")
            self._step_state(task_id, seq, step["state"], states.STEP_PENDING, "safe to repeat")
            step["state"] = states.STEP_PENDING

        try:
            arguments = resolve_refs(step["arguments"], results)
        except UnresolvedReference as error:
            self._step_state(task_id, seq, step["state"], states.STEP_SKIPPED, str(error))
            return "failed", f"Step {step['step_id']}: {error}"

        sources = sorted({ref_step_id(p) for p in iter_refs(step["arguments"])} - {None})
        tainted_from = [s for s in sources if results.get(s, {}).get("untrusted")]
        risk = policy.classify_step(tool, tainted=bool(tainted_from))
        self.store.set_step_meta(task_id, seq, risk=risk.level, tainted=bool(tainted_from))

        approval_token = None
        if risk.needs_approval and getattr(self.registry, "enforce_confirmations", True):
            provenance = (f"Values come from untrusted results of step(s) {', '.join(tainted_from)}."
                          if tainted_from else "")
            outcome, detail = self._await_approval(task_id, step, tool, arguments, limits, cancel,
                                                   provenance, deadline)
            if outcome != "approved":
                return outcome, detail
            approval_token = detail
        elif tool.requires_confirmation or tool.risk in {"confirm", "dangerous"}:
            # enforce_confirmations is off (tests only); nothing to approve.
            pass

        retries_left = limits.max_retries_per_step
        while True:
            if cancel.cancelled:
                self._step_state(task_id, seq, self._current(task_id, seq), states.STEP_CANCELLED, "cancelled")
                return "cancelled", "cancelled"
            calls = self.store.increment(task_id, "tool_calls")
            if calls > limits.max_tool_calls:
                self._step_state(task_id, seq, self._current(task_id, seq),
                                 states.STEP_SKIPPED if self._current(task_id, seq) == states.STEP_PENDING else states.STEP_CANCELLED,
                                 "tool call limit reached")
                return "limit", f"The task reached its limit of {limits.max_tool_calls} tool calls."
            self._step_state(task_id, seq, self._current(task_id, seq), states.STEP_RUNNING, "")
            attempt = self.store.start_attempt(task_id, seq)
            self.on_event(task_id, "step_started", {"step_id": step["step_id"], "tool": step["tool"],
                                                    "attempt": attempt})
            timeout = min(limits.step_timeout_s, max(0.0, deadline - self.clock()))
            try:
                result = self._call_with_timeout(
                    tool.name, arguments, timeout,
                    approval_token=approval_token, agent_scope=agent_scope,
                    task_id=task_id, step_id=step["step_id"],
                )
            except Exception as error:  # noqa: BLE001 - classified below
                code = getattr(error, "code", type(error).__name__)
                message = str(error) or type(error).__name__
                self.store.finish_attempt(task_id, seq, attempt, "error", code, message)
                retryable = self._may_retry(tool, error, approval_token)
                if retryable and retries_left > 0 and self.clock() < deadline:
                    retries_left -= 1
                    self._step_state(task_id, seq, states.STEP_RUNNING, states.STEP_PENDING,
                                     f"retrying after {code}")
                    continue
                self._step_state(task_id, seq, states.STEP_RUNNING, states.STEP_FAILED, message)
                return "failed", f"Step {step['step_id']} ({step['tool']}) failed: {message}"

            stored = self.store.save_result(task_id, step["step_id"], result,
                                            max_chars=limits.max_output_chars,
                                            untrusted=policy.produces_untrusted(tool))
            if not result.ok:
                self.store.finish_attempt(task_id, seq, attempt, "failed", result.error_code, result.display)
                if result.retryable and retries_left > 0 and (tool.idempotent or not policy.is_write(tool)):
                    retries_left -= 1
                    self._step_state(task_id, seq, states.STEP_RUNNING, states.STEP_PENDING, "retrying")
                    continue
                self._step_state(task_id, seq, states.STEP_RUNNING, states.STEP_FAILED,
                                 stored["display"][:300])
                return "failed", f"Step {step['step_id']} ({step['tool']}) did not succeed: {stored['display'][:200]}"
            if result.verified is False:
                self.store.finish_attempt(task_id, seq, attempt, "unverified", "verify_failed",
                                          "The verify check did not pass.")
                self._step_state(task_id, seq, states.STEP_RUNNING, states.STEP_FAILED,
                                 "The tool said it worked, but the check afterwards did not confirm it.")
                return "failed", (f"Step {step['step_id']} ({step['tool']}) reported success, "
                                  "but the check afterwards did not confirm it.")
            self.store.finish_attempt(task_id, seq, attempt, "ok")
            self._step_state(task_id, seq, states.STEP_RUNNING, states.STEP_SUCCEEDED,
                             "verified" if result.verified else "")
            self.on_event(task_id, "step_succeeded", {"step_id": step["step_id"], "tool": step["tool"],
                                                      "verified": result.verified})
            return "succeeded", ""

    # ---- approvals -------------------------------------------------------

    def _await_approval(self, task_id, step, tool, arguments, limits, cancel, provenance, deadline):
        seq = step["seq"]
        try:
            record = self.registry.request_approval(
                tool.name, arguments, channel="both",
                expiry_seconds=limits.approval_timeout_s,
            )
        except ToolError as error:
            self._step_state(task_id, seq, step["state"], states.STEP_SKIPPED, str(error))
            return "failed", f"Step {step['step_id']}: {error}"
        summary = record.summary or approval_summary(tool, arguments)
        if provenance:
            record.summary = f"{summary}. Note: {provenance}"
        self.store.record_approval(task_id, step["step_id"], record.approval_id, record.summary, provenance)
        self._step_state(task_id, seq, step["state"], states.STEP_AWAITING_APPROVAL, "")
        self._task_state(task_id, states.AWAITING_APPROVAL, record.summary)
        self.on_event(task_id, "approval_needed", {"step_id": step["step_id"], "approval_id": record.approval_id,
                                                    "summary": record.summary})
        if self.on_approval_needed is not None:
            self.on_approval_needed(task_id, step, record, provenance)

        manager = self.registry.approval_manager
        wait_until = min(deadline, self.clock() + limits.approval_timeout_s)
        while True:
            current = manager.get(record.approval_id)
            state = current.state if current is not None else "denied"
            if state == "approved":
                self.store.set_approval_outcome(task_id, record.approval_id, "approved")
                self._task_state(task_id, states.RUNNING, "approved")
                self._step_state(task_id, seq, states.STEP_AWAITING_APPROVAL, states.STEP_PENDING, "approved")
                return "approved", record.approval_id
            if state in {"denied", "expired", "consumed"} or cancel.cancelled or self.clock() > wait_until:
                if state == "pending":
                    manager.deny(record.approval_id, "both")
                    state = "cancelled" if cancel.cancelled else "expired"
                self.store.set_approval_outcome(task_id, record.approval_id, state)
                if cancel.cancelled:
                    self._step_state(task_id, seq, states.STEP_AWAITING_APPROVAL, states.STEP_CANCELLED, "cancelled")
                    return "cancelled", "cancelled"
                self._step_state(task_id, seq, states.STEP_AWAITING_APPROVAL, states.STEP_DENIED,
                                 "You declined this step." if state == "denied" else "The approval expired.")
                self._task_state(task_id, states.RUNNING, state)
                why = "you declined it" if state == "denied" else "the approval expired"
                return "blocked", f"Step {step['step_id']} ({summary}) did not run because {why}."
            cancel.wait(self.poll_interval)

    # ---- helpers ---------------------------------------------------------

    def _call_with_timeout(self, name, arguments, timeout, **kwargs):
        """Run registry.execute in a worker thread so a hung tool cannot stall
        the engine. Python cannot kill the thread; it is left as a daemon and
        its late result is discarded."""
        box: dict[str, Any] = {}

        def target():
            try:
                box["result"] = self.registry.execute(name, arguments, **kwargs)
            except BaseException as error:  # noqa: BLE001
                box["error"] = error

        worker = threading.Thread(target=target, daemon=True, name=f"sunday-step-{name}")
        worker.start()
        worker.join(timeout if timeout > 0 else 0.001)
        if worker.is_alive():
            raise StepTimeout(f"The step took longer than {timeout:.0f} seconds.")
        if "error" in box:
            raise box["error"]
        return box["result"]

    @staticmethod
    def _may_retry(tool, error, approval_token) -> bool:
        if approval_token is not None:
            return False  # approvals are single-use; never replay an approved action
        transient = isinstance(error, TRANSIENT_ERRORS) or getattr(error, "retryable", False)
        if not transient:
            return False
        # A timeout means the side effect may have happened.
        return bool(tool.idempotent or not policy.is_write(tool))

    def _try_replan(self, task_id, step, reason, limits) -> bool:
        if self.replanner is None:
            return False
        task = self.store.get_task(task_id)
        if task["replans"] >= limits.max_replans:
            self.store.add_event(task_id, "replan_limit", {"limit": limits.max_replans})
            return False
        self._task_state(task_id, states.REPLANNING, reason)
        self.store.increment(task_id, "replans")
        try:
            new_steps = self.replanner(task_id, self._current_row(task_id, step["seq"]), reason)
        except Exception as error:  # noqa: BLE001
            self.store.add_event(task_id, "replan_error", {"error": str(error)[:300]})
            new_steps = None
        if not new_steps:
            self._task_state(task_id, states.RUNNING, "replan gave no steps")
            return False
        existing = self.store.get_steps(task_id)
        live = [s for s in existing if s["state"] not in {states.STEP_SKIPPED}]
        if len([s for s in live if s["state"] == states.STEP_SUCCEEDED]) + len(new_steps) > limits.max_steps + limits.max_replans * 2:
            self._task_state(task_id, states.RUNNING, "replan too long")
            return False
        self.store.replace_remaining_steps(task_id, new_steps)
        self._task_state(task_id, states.RUNNING, "replanned")
        self.on_event(task_id, "replanned", {"steps": [s.id for s in new_steps]})
        return True

    def _next_step(self, task_id):
        for step in self.store.get_steps(task_id):
            if step["state"] in {states.STEP_PENDING, states.STEP_UNKNOWN}:
                return step
        return None

    def _succeeded_ids(self, task_id) -> set[str]:
        return {s["step_id"] for s in self.store.get_steps(task_id) if s["state"] == states.STEP_SUCCEEDED}

    def _current(self, task_id, seq) -> str:
        return self._current_row(task_id, seq)["state"]

    def _current_row(self, task_id, seq):
        return next(s for s in self.store.get_steps(task_id) if s["seq"] == seq)

    def _step_state(self, task_id, seq, _expected_current, new_state, reason):
        current = self._current(task_id, seq)
        if current == new_state:
            return
        self.store.set_step_state(task_id, seq, new_state, reason)

    def _task_state(self, task_id, new_state, reason):
        task = self.store.get_task(task_id)
        if task["state"] == new_state:
            return
        self.store.set_task_state(task_id, new_state, reason)
        self.on_event(task_id, "task_state", {"state": new_state, "reason": reason})

    def _remaining_to(self, task_id, new_state, reason):
        for step in self.store.get_steps(task_id):
            if step["state"] in {states.STEP_PENDING, states.STEP_UNKNOWN, states.STEP_AWAITING_APPROVAL}:
                target = new_state
                if step["state"] == states.STEP_UNKNOWN and new_state == states.STEP_SKIPPED:
                    target = states.STEP_SKIPPED
                self.store.set_step_state(task_id, step["seq"], target, reason)

    def _finish(self, task_id):
        steps = self.store.get_steps(task_id)
        bad = [s for s in steps if s["state"] in {states.STEP_FAILED, states.STEP_DENIED, states.STEP_CANCELLED}
               and not self._replaced(s, steps)]
        dep_skips = [s for s in steps if s["state"] == states.STEP_SKIPPED and s["reason"].startswith("Depends on")]
        if bad or dep_skips:
            self._task_state(task_id, states.FAILED, "Some steps did not succeed.")
        else:
            self._task_state(task_id, states.COMPLETED, "All steps succeeded.")
        return self.store.get_task(task_id)

    @staticmethod
    def _replaced(step, steps) -> bool:
        return any(s["seq"] > step["seq"] for s in steps) and step["state"] == states.STEP_SKIPPED

    def _cancel(self, task_id, reason):
        self._remaining_to(task_id, states.STEP_CANCELLED, reason or "cancelled")
        task = self.store.get_task(task_id)
        if task["state"] not in states.TERMINAL_TASK_STATES:
            if task["state"] == states.AWAITING_INPUT or task["state"] in states.TASK_TRANSITIONS and \
                    states.CANCELLED in states.TASK_TRANSITIONS[task["state"]]:
                self._task_state(task_id, states.CANCELLED, reason or "cancelled")
        return self.store.get_task(task_id)

    def _fail(self, task_id, step, reason, step_state=None):
        if step is not None and step_state is not None:
            self.store.set_step_state(task_id, step["seq"], step_state, reason)
        self._remaining_to(task_id, states.STEP_SKIPPED, "not run: " + reason)
        task = self.store.get_task(task_id)
        if task["state"] not in states.TERMINAL_TASK_STATES:
            if task["state"] != states.RUNNING and states.FAILED not in states.TASK_TRANSITIONS[task["state"]]:
                self._task_state(task_id, states.RUNNING, "finishing")
            self._task_state(task_id, states.FAILED, reason)
        return self.store.get_task(task_id)
