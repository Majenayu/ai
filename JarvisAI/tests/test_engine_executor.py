"""Phase 2 M2: task store, executor, state machine, limits, retries,
cancellation, approvals, crash recovery and the no-false-success rule.
All tools are fakes from tests/engine_fakes.py."""

import tempfile
import threading
import time
import unittest
from pathlib import Path

from sunday.engine import CancelToken, Executor, IllegalTransition, Limits, Plan, PlanStep, TaskStore
from sunday.engine import states
from sunday.engine.plan import validate_structure
from sunday.engine.report import build_report

from engine_fakes import FakeWorld, approve_when_asked, make_registry


def plan(*steps, goal="test goal"):
    return Plan(goal=goal, steps=[PlanStep(*s) if isinstance(s, tuple) else s for s in steps])


class EngineTestCase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.store = TaskStore(Path(self.tmp.name) / "tasks.db")
        self.world = FakeWorld()
        self.registry = make_registry(self.world)

    def tearDown(self):
        self.tmp.cleanup()

    def run_plan(self, p, limits=Limits(), cancel=None, **executor_kwargs):
        self.assertEqual(validate_structure(p, self.registry, limits), [])
        task_id = self.store.create_task(p, limits)
        executor = Executor(self.registry, self.store, poll_interval=0.01, **executor_kwargs)
        task = executor.run(task_id, cancel)
        return task_id, task, build_report(self.store, task_id)

    def step_states(self, task_id):
        return {s["step_id"]: s["state"] for s in self.store.get_steps(task_id)}


class SuccessAndReferences(EngineTestCase):
    def test_two_steps_with_reference_complete_and_verify(self):
        task_id, task, report = self.run_plan(plan(
            PlanStep("s1", "fake_lookup"),
            PlanStep("s2", "fake_save_note",
                     {"title": "Review", "body": {"$ref": "s1.data.slot"}}, ["s1"]),
        ))
        self.assertEqual(task["state"], states.COMPLETED)
        self.assertEqual(self.world.notes["Review"], "2027-01-10T10:00:00")
        self.assertEqual(len(report["completed"]), 2)
        self.assertTrue(report["completed"][1]["verified"])
        self.assertEqual(report["changed"], ["note:Review"])
        self.assertIn("Done", report["text"])

    def test_reference_to_missing_field_skips_step_and_fails(self):
        task_id, task, report = self.run_plan(plan(
            PlanStep("s1", "fake_lookup"),
            PlanStep("s2", "fake_save_note",
                     {"title": "x", "body": {"$ref": "s1.data.nope"}}, ["s1"]),
        ))
        self.assertEqual(task["state"], states.FAILED)
        self.assertEqual(self.world.count("fake_save_note"), 0)

    def test_checkpoints_after_every_step(self):
        task_id, _, _ = self.run_plan(plan(PlanStep("s1", "fake_lookup"), PlanStep("s2", "fake_lookup")))
        kinds = [e["kind"] for e in self.store.get_events(task_id)]
        self.assertGreaterEqual(kinds.count("step_state"), 4)  # running+succeeded per step
        self.assertEqual(len(self.store.get_attempts(task_id)), 2)


class NoFalseSuccess(EngineTestCase):
    def test_verify_failure_means_failure(self):
        task_id, task, report = self.run_plan(plan(PlanStep("s1", "fake_lying_save", {"title": "t"})))
        self.assertEqual(task["state"], states.FAILED)
        self.assertEqual(report["completed"], [])
        self.assertNotIn("Done", report["text"])

    def test_tool_failure_stops_dependents(self):
        task_id, task, report = self.run_plan(plan(
            PlanStep("s1", "fake_fail"),
            PlanStep("s2", "fake_save_note", {"title": "x"}, ["s1"]),
        ))
        self.assertEqual(task["state"], states.FAILED)
        self.assertEqual(self.world.count("fake_save_note"), 0)
        self.assertEqual(self.step_states(task_id)["s2"], states.STEP_SKIPPED)


class Retries(EngineTestCase):
    def test_transient_read_is_retried(self):
        self.world.flaky_failures = 2
        task_id, task, _ = self.run_plan(plan(PlanStep("s1", "fake_flaky_read")))
        self.assertEqual(task["state"], states.COMPLETED)
        self.assertEqual(self.world.count("fake_flaky_read"), 3)

    def test_retry_limit(self):
        self.world.flaky_failures = 10
        task_id, task, _ = self.run_plan(plan(PlanStep("s1", "fake_flaky_read")),
                                         Limits(max_retries_per_step=1))
        self.assertEqual(task["state"], states.FAILED)
        self.assertEqual(self.world.count("fake_flaky_read"), 2)

    def test_write_with_possible_side_effect_is_not_retried(self):
        task_id, task, _ = self.run_plan(plan(PlanStep("s1", "fake_flaky_write")))
        self.assertEqual(task["state"], states.FAILED)
        self.assertEqual(self.world.count("fake_flaky_write"), 1)

    def test_non_transient_failure_not_retried(self):
        self.run_plan(plan(PlanStep("s1", "fake_fail")))
        self.assertEqual(self.world.count("fake_fail"), 1)


class Limits_(EngineTestCase):
    def test_step_timeout(self):
        start = time.monotonic()
        task_id, task, report = self.run_plan(
            plan(PlanStep("s1", "fake_slow", {"seconds": "5"})),
            Limits(step_timeout_s=0.2, max_retries_per_step=0),
        )
        # The tool hangs for 5 s; the executor must give up long before that.
        self.assertLess(time.monotonic() - start, 3.0)
        self.assertEqual(task["state"], states.FAILED)
        self.assertIn("longer than", report["failed"][0]["reason"])

    def test_task_wall_clock(self):
        task_id, task, _ = self.run_plan(
            plan(PlanStep("s1", "fake_slow", {"seconds": "0.3"}), PlanStep("s2", "fake_lookup")),
            Limits(task_timeout_s=0.2, step_timeout_s=5),
        )
        self.assertEqual(task["state"], states.FAILED)
        self.assertEqual(self.world.count("fake_lookup"), 0)

    def test_tool_call_limit(self):
        steps = [PlanStep(f"s{i}", "fake_lookup") for i in range(5)]
        task_id, task, _ = self.run_plan(plan(*steps), Limits(max_tool_calls=3))
        self.assertEqual(task["state"], states.FAILED)
        self.assertEqual(self.world.count("fake_lookup"), 3)
        self.assertIn("limit", task["reason"])

    def test_max_steps_rejected_by_validator(self):
        steps = [PlanStep(f"s{i}", "fake_lookup") for i in range(9)]
        errors = validate_structure(plan(*steps), self.registry, Limits(max_steps=8))
        self.assertTrue(any("limit is 8" in e for e in errors))

    def test_stored_output_is_bounded(self):
        task_id, task, _ = self.run_plan(plan(PlanStep("s1", "fake_big_output")),
                                         Limits(max_output_chars=500))
        stored = self.store.get_results(task_id)["s1"]
        self.assertTrue(stored["truncated"])
        self.assertLessEqual(len(stored["data"]["preview"]), 500)

    def test_reference_into_truncated_result_fails(self):
        task_id, task, _ = self.run_plan(plan(
            PlanStep("s1", "fake_big_output"),
            PlanStep("s2", "fake_save_note", {"title": {"$ref": "s1.data.blob"}}, ["s1"]),
        ), Limits(max_output_chars=500))
        self.assertEqual(task["state"], states.FAILED)
        self.assertEqual(self.world.count("fake_save_note"), 0)


class Cancellation(EngineTestCase):
    def test_cancel_between_steps(self):
        cancel = CancelToken()
        p = plan(PlanStep("s1", "fake_slow", {"seconds": "0.3"}), PlanStep("s2", "fake_lookup"))
        task_id = self.store.create_task(p, Limits())
        executor = Executor(self.registry, self.store, poll_interval=0.01)
        timer = threading.Timer(0.1, cancel.cancel, args=("user said stop",))
        timer.start()
        task = executor.run(task_id, cancel)
        self.assertEqual(task["state"], states.CANCELLED)
        self.assertEqual(self.world.count("fake_lookup"), 0)
        self.assertEqual(self.step_states(task_id)["s2"], states.STEP_CANCELLED)
        self.assertIn("Cancelled", build_report(self.store, task_id)["text"])


class Approvals(EngineTestCase):
    def mail_plan(self):
        return plan(PlanStep("s1", "fake_send_mail", {"to": "bob@example.com"}))

    def test_approval_granted(self):
        cb = approve_when_asked(self.registry, "approve")
        task_id, task, report = self.run_plan(self.mail_plan(), on_approval_needed=cb)
        self.assertEqual(task["state"], states.COMPLETED)
        self.assertEqual(self.world.count("fake_send_mail"), 1)
        self.assertEqual(self.store.get_approvals(task_id)[0]["outcome"], "approved")

    def test_approval_denied(self):
        cb = approve_when_asked(self.registry, "deny")
        task_id, task, report = self.run_plan(self.mail_plan(), on_approval_needed=cb)
        self.assertEqual(task["state"], states.BLOCKED)
        self.assertEqual(self.world.count("fake_send_mail"), 0)
        self.assertTrue(report["needs_user"])

    def test_approval_expires(self):
        cb = approve_when_asked(self.registry, "ignore")
        task_id, task, report = self.run_plan(self.mail_plan(), Limits(approval_timeout_s=0.2),
                                              on_approval_needed=cb)
        self.assertEqual(task["state"], states.BLOCKED)
        self.assertEqual(self.world.count("fake_send_mail"), 0)
        self.assertIn("expired", report["text"])

    def test_no_callback_means_no_send(self):
        task_id, task, _ = self.run_plan(self.mail_plan(), Limits(approval_timeout_s=0.1))
        self.assertEqual(self.world.count("fake_send_mail"), 0)

    def test_untrusted_content_taints_later_write(self):
        """Injection: an email asks for an action; a plan that copies its text
        into a safe write must still ask for approval and show provenance."""
        cb = approve_when_asked(self.registry, "deny")
        task_id, task, _ = self.run_plan(plan(
            PlanStep("s1", "fake_read_inbox"),
            PlanStep("s2", "fake_save_note", {"title": "inbox", "body": {"$ref": "s1.data.body"}}, ["s1"]),
        ), on_approval_needed=cb)
        self.assertEqual(self.world.count("fake_save_note"), 0)
        step_id, summary, provenance = cb.seen[0]
        self.assertEqual(step_id, "s2")
        self.assertIn("untrusted", provenance)
        self.assertTrue(self.store.get_steps(task_id)[1]["tainted"])

    def test_untainted_safe_write_needs_no_approval(self):
        cb = approve_when_asked(self.registry, "deny")
        task_id, task, _ = self.run_plan(plan(PlanStep("s1", "fake_save_note", {"title": "t"})),
                                         on_approval_needed=cb)
        self.assertEqual(task["state"], states.COMPLETED)
        self.assertEqual(cb.seen, [])


class CrashRecovery(EngineTestCase):
    def test_running_task_becomes_interrupted_and_unknown_write_not_repeated(self):
        p = plan(PlanStep("s1", "fake_save_note", {"title": "t"}), PlanStep("s2", "fake_lookup"))
        task_id = self.store.create_task(p, Limits())
        # Simulate a crash in the middle of s1.
        self.store.set_task_state(task_id, states.RUNNING)
        self.store.set_step_state(task_id, 0, states.STEP_RUNNING)
        reopened = TaskStore(self.store.path)
        self.assertEqual(reopened.mark_interrupted_on_startup(), [task_id])
        self.assertEqual(reopened.get_task(task_id)["state"], states.INTERRUPTED)
        self.assertEqual(reopened.get_steps(task_id)[0]["state"], states.STEP_UNKNOWN)
        task = Executor(self.registry, reopened).run(task_id)
        self.assertEqual(task["state"], states.BLOCKED)
        self.assertEqual(self.world.count("fake_save_note"), 0)
        self.assertIn("may already have run", task["reason"])

    def test_interrupted_read_step_is_resumed(self):
        p = plan(PlanStep("s1", "fake_lookup"), PlanStep("s2", "fake_lookup"))
        task_id = self.store.create_task(p, Limits())
        self.store.set_task_state(task_id, states.RUNNING)
        self.store.set_step_state(task_id, 0, states.STEP_RUNNING)
        self.store.mark_interrupted_on_startup()
        task = Executor(self.registry, self.store).run(task_id)
        self.assertEqual(task["state"], states.COMPLETED)
        self.assertEqual(self.world.count("fake_lookup"), 2)


class StateMachine(EngineTestCase):
    def test_illegal_transitions_raise(self):
        task_id = self.store.create_task(plan(PlanStep("s1", "fake_lookup")), Limits())
        with self.assertRaises(IllegalTransition):
            self.store.set_task_state(task_id, states.COMPLETED)  # planned -> completed
        self.store.set_task_state(task_id, states.RUNNING)
        self.store.set_task_state(task_id, states.CANCELLED)
        with self.assertRaises(IllegalTransition):
            self.store.set_task_state(task_id, states.RUNNING)  # terminal
        with self.assertRaises(IllegalTransition):
            self.store.set_step_state(task_id, 0, states.STEP_SUCCEEDED)  # pending -> succeeded


class Validator(EngineTestCase):
    def test_rejects_unknown_tool_bad_args_forward_refs_and_cycles(self):
        errors = validate_structure(plan(
            PlanStep("s1", "rm_rf_everything"),
            PlanStep("s2", "fake_save_note", {"title": 5}),
            PlanStep("s3", "fake_save_note", {"title": {"$ref": "s4.data.x"}}, ["s4"]),
            PlanStep("s4", "fake_lookup", {}, ["s3"]),
            PlanStep("s4", "fake_lookup"),
        ), self.registry, Limits())
        joined = " | ".join(errors)
        self.assertIn("unknown or disabled tool", joined)
        self.assertIn("must be a string", joined)
        self.assertIn("not an earlier step", joined)
        self.assertIn("duplicate id", joined)

    def test_reference_must_be_declared_dependency(self):
        errors = validate_structure(plan(
            PlanStep("s1", "fake_lookup"),
            PlanStep("s2", "fake_save_note", {"title": {"$ref": "s1.data.slot"}}),
        ), self.registry, Limits())
        self.assertTrue(any("depends_on" in e for e in errors))

    def test_agent_scope(self):
        errors = validate_structure(plan(PlanStep("s1", "fake_send_mail", {"to": "x"})),
                                    self.registry, Limits(), agent_scope={"files"})
        self.assertTrue(any("scope" in e for e in errors))


if __name__ == "__main__":
    unittest.main()
