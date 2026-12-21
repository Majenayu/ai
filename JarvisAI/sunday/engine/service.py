"""TaskEngine: ties planner, executor, store and the conversation together
(Phase 2 M4).

* start(goal) plans and runs in a background thread, so the voice turn and
  its 12-second chat budget are not blocked. Each model call keeps its own
  timeout.
* Progress goes out through ``notify(snapshot)`` (HUD plan panel) and short
  spoken updates through ``speak`` (skipped in quiet mode).
* Approvals: the engine announces one approval at a time. A voice "yes"
  or a HUD click approves only that exact approval id.
* cancel() / cancel_all() stop the running task between steps and while it
  waits for approval. resume_latest() continues the newest interrupted or
  blocked task.
"""

from __future__ import annotations

import threading
import time
from typing import Any, Callable

from . import states
from .executor import CancelToken, Executor
from .plan import Limits, Plan
from .planner import Planner, PlannerUnavailable
from .report import build_report
from .store import TaskStore


class TaskEngine:
    def __init__(
        self,
        registry_getter: Callable[[], Any],
        store: TaskStore,
        planner: Planner | None,
        *,
        limits: Limits | None = None,
        speak: Callable[[str], Any] | None = None,
        notify: Callable[[dict[str, Any] | None], Any] | None = None,
        announce_approval: Callable[[str, str, float], Any] | None = None,
        clock: Callable[[], float] = time.monotonic,
        long_step_seconds: float = 4.0,
    ):
        self.registry_getter = registry_getter
        self.store = store
        self.planner = planner
        self.limits = limits or Limits()
        self.speak = speak or (lambda _text: None)
        self.notify = notify or (lambda _snapshot: None)
        self.announce_approval = announce_approval
        self.clock = clock
        self.long_step_seconds = long_step_seconds
        self.quiet = False
        self._lock = threading.RLock()
        self._active: dict[str, CancelToken] = {}
        self._threads: dict[str, threading.Thread] = {}
        self._pending_approval: tuple[str, str, float] | None = None  # (task, approval, expires)
        self._awaiting_input: str | None = None
        self._step_started_at: dict[str, float] = {}

    # ---- lifecycle -------------------------------------------------------

    def recover(self) -> list[str]:
        """Call once at start-up: mark crashed tasks interrupted."""
        return self.store.mark_interrupted_on_startup()

    def start(self, goal: str, *, agent_id: str = "sunday", agent_scope: set[str] | None = None,
              working_memory: dict[str, Any] | None = None, wait: bool = False) -> str | None:
        """Plan and run ``goal``. Returns the task id once created (or None
        when planning fails before a task exists)."""
        if self.planner is None:
            self.speak("Multi-step tasks need a planning model, and none is set up.")
            return None
        created: dict[str, Any] = {}
        ready = threading.Event()

        def worker():
            try:
                self.speak("On it. Let me plan that.") if not self.quiet else None
                try:
                    outcome = self.planner.plan(goal, self.limits, agent_scope=agent_scope,
                                                working_memory=working_memory)
                except PlannerUnavailable as error:
                    self.speak(str(error))
                    return
                if outcome.questions:
                    task_id = self.store.create_task(Plan(goal, [], outcome.questions), self.limits,
                                                     agent_id=agent_id, state=states.AWAITING_INPUT)
                    created["id"] = task_id
                    with self._lock:
                        self._awaiting_input = task_id
                    self._publish(task_id)
                    self.speak(" ".join(outcome.questions[:2]))
                    return
                if not outcome.ok:
                    reason = "; ".join(outcome.errors[:2]) or "the plan was not valid"
                    self.speak(f"I couldn't make a safe plan for that: {reason}.")
                    return
                task_id = self.store.create_task(outcome.plan, self.limits, agent_id=agent_id)
                created["id"] = task_id
                ready.set()
                count = len(outcome.plan.steps)
                if not self.quiet:
                    self.speak(f"I'll do that in {count} step{'s' if count != 1 else ''}.")
                self._run(task_id, agent_scope)
            finally:
                ready.set()
                with self._lock:
                    self._threads.pop(f"worker-{id(threading.current_thread())}", None)

        thread = threading.Thread(target=worker, daemon=True, name="sunday-task-engine")
        with self._lock:
            self._threads[f"worker-{id(thread)}"] = thread
        thread.start()
        if wait:
            thread.join()
        else:
            ready.wait(timeout=2.0)  # planner may be slow under load; task id matters
        return created.get("id")

    def answer(self, text: str, *, agent_scope: set[str] | None = None, wait: bool = False) -> bool:
        """Use the user's reply to a planner question and continue that task."""
        with self._lock:
            task_id = self._awaiting_input
            self._awaiting_input = None
        if task_id is None or self.planner is None:
            return False
        task = self.store.get_task(task_id)
        goal = f"{task['goal']}\nThe user answered: {text.strip()[:300]}"

        def worker():
            outcome = self.planner.plan(goal, task["limits"], agent_scope=agent_scope)
            if not outcome.ok:
                self.store.set_task_state(task_id, states.FAILED,
                                          "Still missing information." if outcome.questions
                                          else "; ".join(outcome.errors[:2]))
                self._publish(task_id)
                self.speak(build_report(self.store, task_id)["text"])
                with self._lock:
                    self._threads.pop(f"worker-{id(threading.current_thread())}", None)
                return
            self.store.replace_remaining_steps(task_id, outcome.plan.steps)
            self._run(task_id, agent_scope)

        thread = threading.Thread(target=worker, daemon=True, name="sunday-task-answer")
        with self._lock:
            self._threads[f"worker-{id(thread)}"] = thread
        thread.start()
        if wait:
            thread.join()
        return True

    @property
    def awaiting_input(self) -> bool:
        return self._awaiting_input is not None

    def resume_latest(self, *, wait: bool = False) -> str | None:
        """Continue the newest interrupted/blocked task. Denied approvals are
        asked again; steps that may already have run are never repeated."""
        candidates = self.store.list_tasks(states_in={states.INTERRUPTED, states.BLOCKED}, limit=1)
        if not candidates:
            self.speak("There is no paused task to continue.")
            return None
        task_id = candidates[0]["id"]
        for step in self.store.get_steps(task_id):
            if step["state"] == states.STEP_DENIED:
                self.store.set_step_state(task_id, step["seq"], states.STEP_PENDING,
                                          "asking again because you said continue")
        if not any(s["state"] in {states.STEP_PENDING, states.STEP_UNKNOWN}
                   for s in self.store.get_steps(task_id)):
            self.speak(build_report(self.store, task_id)["text"])
            return task_id
        self.speak(f"Continuing: {candidates[0]['goal'][:120]}") if not self.quiet else None
        thread = threading.Thread(target=self._run, args=(task_id, None), daemon=True,
                                  name="sunday-task-resume")
        with self._lock:
            self._threads[task_id] = thread
        thread.start()
        if wait:
            thread.join()
        return task_id

    def cancel(self, task_id: str | None = None, reason: str = "You asked me to stop.") -> bool:
        with self._lock:
            tokens = ([self._active[task_id]] if task_id in self._active
                      else list(self._active.values()) if task_id in (None, "") else [])
            input_task = self._awaiting_input
            if task_id in (None, "", input_task) and input_task is not None:
                self._awaiting_input = None
                self.store.set_task_state(input_task, states.CANCELLED, reason)
                self._publish(input_task)
                return True
        for token in tokens:
            token.cancel(reason)
        return bool(tokens)

    def cancel_all(self, reason: str = "cancelled") -> int:
        with self._lock:
            tokens = list(self._active.values())
            self._pending_approval = None
        for token in tokens:
            token.cancel(reason)
        if self._awaiting_input:
            self.cancel(self._awaiting_input, reason)
        return len(tokens)

    def has_active_task(self) -> bool:
        with self._lock:
            return bool(self._active)

    def wait_idle(self, timeout: float = 10.0) -> bool:
        end = time.monotonic() + timeout
        while time.monotonic() < end:
            with self._lock:
                for key in [k for k, t in self._threads.items() if not t.is_alive()]:
                    self._threads.pop(key, None)
                threads = list(self._threads.values())
            if not threads:
                return True
            for thread in threads:
                thread.join(max(0.0, end - time.monotonic()))
        return False

    # ---- approvals -------------------------------------------------------

    @property
    def pending_approval_id(self) -> str | None:
        with self._lock:
            if self._pending_approval and self._pending_approval[2] > self.clock():
                return self._pending_approval[1]
            return None

    def decide(self, approval_id: str, approve: bool, channel: str) -> tuple[bool, str]:
        """Voice yes/no or HUD click. Only the announced approval id is accepted."""
        with self._lock:
            pending = self._pending_approval
            if pending is None or pending[1] != approval_id:
                return False, "That approval is not the one waiting."
            self._pending_approval = None
        manager = self.registry_getter().approval_manager
        return manager.approve(approval_id, channel) if approve else manager.deny(approval_id, channel)

    def _on_approval_needed(self, task_id, step, record, provenance):
        expires = self.clock() + self.limits.approval_timeout_s
        with self._lock:
            self._pending_approval = (task_id, record.approval_id, expires)
        self._publish(task_id)
        if self.announce_approval is not None:
            self.announce_approval(record.approval_id, record.summary, self.limits.approval_timeout_s)

    # ---- running ---------------------------------------------------------

    def _run(self, task_id: str, agent_scope: set[str] | None) -> None:
        token = CancelToken()
        with self._lock:
            self._active[task_id] = token
            self._threads[task_id] = threading.current_thread()
        try:
            executor = Executor(
                self.registry_getter(), self.store,
                on_event=self._on_event,
                on_approval_needed=self._on_approval_needed,
                replanner=self._replanner(agent_scope),
            )
            executor.run(task_id, token, agent_scope)
        except Exception as error:  # noqa: BLE001 - never kill the assistant
            task = self.store.get_task(task_id)
            if task and task["state"] not in states.TERMINAL_TASK_STATES:
                try:
                    if task["state"] != states.RUNNING:
                        self.store.set_task_state(task_id, states.RUNNING, "error")
                    self.store.set_task_state(task_id, states.FAILED, f"Engine error: {error}")
                except Exception:  # noqa: BLE001
                    pass
        finally:
            self._publish(task_id)
            report = build_report(self.store, task_id)
            self.speak(report["text"])
            with self._lock:
                self._active.pop(task_id, None)
                current = threading.current_thread()
                for key in [k for k, t in self._threads.items() if t is current]:
                    self._threads.pop(key, None)
                if self._pending_approval and self._pending_approval[0] == task_id:
                    self._pending_approval = None

    def _replanner(self, agent_scope):
        if self.planner is None:
            return None

        def replan(task_id, failed_step, reason):
            outcome = self.planner.replan(self.store, task_id, failed_step, reason, agent_scope=agent_scope)
            return outcome.plan.steps if outcome.ok else None

        return replan

    def _on_event(self, task_id: str, kind: str, payload: dict[str, Any]) -> None:
        now = self.clock()
        if kind == "step_started":
            self._step_started_at[task_id] = now
        elif kind == "step_succeeded":
            started = self._step_started_at.pop(task_id, now)
            if not self.quiet and now - started >= self.long_step_seconds:
                self.speak(f"Finished {payload['tool'].replace('_', ' ')}.")
        self._publish(task_id)

    def snapshot(self, task_id: str) -> dict[str, Any] | None:
        task = self.store.get_task(task_id)
        if task is None:
            return None
        return {
            "task_id": task_id,
            "goal": task["goal"][:200],
            "state": task["state"],
            "reason": task["reason"][:200],
            "steps": [{"id": s["step_id"], "tool": s["tool"], "state": s["state"], "risk": s["risk"]}
                      for s in self.store.get_steps(task_id)],
            "approval_id": self.pending_approval_id,
            "questions": task["questions"],
        }

    def _publish(self, task_id: str) -> None:
        try:
            self.notify(self.snapshot(task_id))
        except Exception:  # noqa: BLE001 - UI problems must not stop the task
            pass
