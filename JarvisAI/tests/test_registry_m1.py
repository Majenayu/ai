"""Phase 2 M1: structured results, approval tokens, permission/scope checks,
verify hooks and the audit log, exercised through PluginRegistry.execute()."""

import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from sunday.plugins.base import PluginContext, PluginResult
from sunday.plugins.registry import PluginRegistry, ToolError, ToolSpec
from sunday.security.audit import AuditLog, redact

SCHEMA = {
    "type": "object",
    "properties": {"to": {"type": "string"}, "body": {"type": "string"}},
    "required": ["to"],
    "additionalProperties": False,
}


def fake_tool(name="fake_send", risk="confirm", calls=None, **extra):
    calls = calls if calls is not None else []

    def run(**arguments):
        calls.append(arguments)
        return PluginResult(True, f"done {arguments.get('to')}", "done", {"n": len(calls)})

    return ToolSpec(
        name=name,
        description="Fake tool for tests.",
        parameters=SCHEMA,
        run=run,
        requires_confirmation=risk != "safe",
        risk=risk,
        **extra,
    ), calls


class StructuredResultTests(unittest.TestCase):
    def test_execute_fills_structured_fields(self):
        registry = PluginRegistry()
        tool, _ = fake_tool(risk="safe")
        registry.register(tool)
        result = registry.execute("fake_send", {"to": "a"})
        self.assertTrue(result.ok)
        self.assertEqual(result.speech, "done a")
        self.assertIsNone(result.verified)
        self.assertIsNone(result.approval_id)
        self.assertIsNone(result.error_code)
        self.assertGreaterEqual(result.duration_ms, 0.0)

    def test_run_still_returns_speech_text(self):
        registry = PluginRegistry()
        registry.register(fake_tool(risk="safe")[0])
        self.assertEqual(registry.run("fake_send", {"to": "b"}), "done b")

    def test_failed_result_gets_error_code(self):
        registry = PluginRegistry()
        registry.register(ToolSpec("bad", "d", {"type": "object", "properties": {}},
                                   lambda: PluginResult(False, "no", "no")))
        self.assertEqual(registry.execute("bad", {}).error_code, "tool_failed")

    def test_dict_results_may_report_changes(self):
        registry = PluginRegistry()
        registry.register(ToolSpec(
            "chg", "d", {"type": "object", "properties": {}},
            lambda: {"ok": True, "speech": "s", "changed": ["row:1"]},
        ))
        self.assertEqual(registry.execute("chg", {}).changed, ("row:1",))

    def test_error_codes_on_refusal(self):
        registry = PluginRegistry()
        registry.register(fake_tool()[0])
        with self.assertRaises(ToolError) as unknown:
            registry.execute("nope", {})
        self.assertEqual(unknown.exception.code, "unknown_tool")
        with self.assertRaises(ToolError) as needs:
            registry.execute("fake_send", {"to": "x"})
        self.assertEqual(needs.exception.code, "approval_required")


class ApprovalTokenTests(unittest.TestCase):
    def setUp(self):
        self.registry = PluginRegistry()
        tool, self.calls = fake_tool()
        self.registry.register(tool)

    def _approved(self, arguments, channel="voice"):
        record = self.registry.request_approval("fake_send", arguments, channel="both")
        ok, _ = self.registry.approval_manager.approve(record.approval_id, channel)
        self.assertTrue(ok)
        return record

    def test_exact_token_runs_once(self):
        record = self._approved({"to": "bob"})
        result = self.registry.execute("fake_send", {"to": "bob"}, approval_token=record.approval_id)
        self.assertTrue(result.ok)
        self.assertEqual(result.approval_id, record.approval_id)
        with self.assertRaises(ToolError) as again:
            self.registry.execute("fake_send", {"to": "bob"}, approval_token=record.approval_id)
        self.assertEqual(again.exception.code, "approval_invalid")
        self.assertEqual(len(self.calls), 1)

    def test_changed_arguments_invalidate_token(self):
        record = self._approved({"to": "bob"})
        with self.assertRaises(ToolError):
            self.registry.execute("fake_send", {"to": "eve"}, approval_token=record.approval_id)
        self.assertEqual(self.calls, [])

    def test_token_for_other_tool_rejected(self):
        other, other_calls = fake_tool(name="other_send")
        self.registry.register(other)
        record = self._approved({"to": "bob"})
        with self.assertRaises(ToolError):
            self.registry.execute("other_send", {"to": "bob"}, approval_token=record.approval_id)
        self.assertEqual(other_calls, [])

    def test_pending_not_approved_token_rejected(self):
        record = self.registry.request_approval("fake_send", {"to": "bob"})
        with self.assertRaises(ToolError):
            self.registry.execute("fake_send", {"to": "bob"}, approval_token=record.approval_id)

    def test_denied_token_rejected(self):
        record = self.registry.request_approval("fake_send", {"to": "bob"})
        self.registry.approval_manager.deny(record.approval_id, "hud")
        with self.assertRaises(ToolError):
            self.registry.execute("fake_send", {"to": "bob"}, approval_token=record.approval_id)

    def test_expired_token_rejected(self):
        now = [1000.0]
        self.registry.approval_manager._clock = lambda: now[0]
        record = self._approved({"to": "bob"})
        now[0] += 61
        with self.assertRaises(ToolError):
            self.registry.execute("fake_send", {"to": "bob"}, approval_token=record.approval_id)
        self.assertEqual(self.calls, [])

    def test_request_approval_validates_arguments(self):
        with self.assertRaises(ToolError):
            self.registry.request_approval("fake_send", {"to": "bob", "evil": 1})

    def test_summary_uses_confirm_text(self):
        registry = PluginRegistry()
        registry.register(fake_tool(confirm_text="send a message to {to}")[0])
        record = registry.request_approval("fake_send", {"to": "bob"})
        self.assertEqual(record.summary, "send a message to bob")

    def test_spoken_confirmation_shim_still_works(self):
        # A spoken yes settles a staged approval for the exact call; a bare
        # yes with nothing pending is rejected (see test_registry_approvals).
        self.registry.request_approval("fake_send", {"to": "bob"})
        result = self.registry.execute("fake_send", {"to": "bob"}, spoken_confirmation=True)
        self.assertTrue(result.ok)
        self.assertIsNotNone(result.approval_id)
        self.assertEqual(len(self.calls), 1)

    def test_kill_switch_cancels_approvals(self):
        record = self._approved({"to": "bob"})
        self.registry.set_kill_switch(True)
        self.registry.set_kill_switch(False)
        with self.assertRaises(ToolError):
            self.registry.execute("fake_send", {"to": "bob"}, approval_token=record.approval_id)


class PermissionTests(unittest.TestCase):
    def test_tool_permissions_must_be_granted_to_plugin(self):
        registry = PluginRegistry()
        registry.register(fake_tool(risk="safe", permissions=("network", "files"),
                                    granted_permissions=("files",))[0])
        with self.assertRaises(ToolError) as error:
            registry.execute("fake_send", {"to": "a"})
        self.assertEqual(error.exception.code, "permission_denied")

    def test_agent_scope_limits_permissions(self):
        registry = PluginRegistry()
        tool, calls = fake_tool(risk="safe", permissions=("email.send",),
                                granted_permissions=("email.send",))
        registry.register(tool)
        with self.assertRaises(ToolError) as error:
            registry.execute("fake_send", {"to": "a"}, agent_scope={"calendar"})
        self.assertEqual(error.exception.code, "scope_denied")
        self.assertTrue(registry.execute("fake_send", {"to": "a"}, agent_scope={"email.send"}).ok)
        self.assertEqual(len(calls), 1)

    def test_legacy_tools_without_grants_still_run(self):
        registry = PluginRegistry()
        registry.register(fake_tool(risk="safe", permissions=("network",))[0])
        self.assertTrue(registry.execute("fake_send", {"to": "a"}).ok)


class VerifyHookTests(unittest.TestCase):
    def _run(self, hook):
        registry = PluginRegistry()
        registry.register(fake_tool(risk="safe", verify_hook=hook)[0])
        return registry.execute("fake_send", {"to": "a"})

    def test_hook_pass(self):
        self.assertTrue(self._run(lambda args, result: True).verified)

    def test_hook_fail(self):
        self.assertFalse(self._run(lambda args, result: False).verified)

    def test_hook_exception_counts_as_unverified(self):
        def boom(args, result):
            raise RuntimeError("x")
        self.assertFalse(self._run(boom).verified)

    def test_calendar_create_verified_through_plugin(self):
        from plugins.calendar import Plugin as CalendarPlugin
        from sunday.plugins.loader import PluginManager

        with tempfile.TemporaryDirectory() as tmp:
            ctx = PluginContext("calendar", tmp, permissions={"calendar", "files", "network"})
            plugin = CalendarPlugin()
            plugin.setup(ctx)
            hook = PluginManager._verify_hook_for({"instance": plugin}, "create_calendar_event")
            self.assertIsNotNone(hook)
            self.assertIsNone(PluginManager._verify_hook_for({"instance": plugin}, "find_free_slot"))
            with patch("plugins.calendar.skills._google_calendar_service", return_value=None):
                args = {"title": "Review", "start_iso": "2027-02-01T10:00:00"}
                result = plugin.handle("create_calendar_event", args)
                self.assertTrue(hook(args, result))
                fake = PluginResult(True, "s", "s", {"event_id": "missing"})
                self.assertFalse(hook(args, fake))


class AuditLogTests(unittest.TestCase):
    def test_success_and_refusal_are_logged_with_redaction(self):
        with tempfile.TemporaryDirectory() as tmp:
            log = AuditLog(Path(tmp) / "audit.jsonl")
            registry = PluginRegistry(audit_log=log)
            registry.register(ToolSpec(
                "login", "d",
                {"type": "object", "properties": {"user": {"type": "string"},
                                                  "password": {"type": "string"}}},
                lambda **a: PluginResult(True, "ok", "ok"),
            ))
            registry.register(fake_tool()[0])
            registry.execute("login", {"user": "me", "password": "hunter2"}, task_id="t1", step_id="s1")
            with self.assertRaises(ToolError):
                registry.execute("fake_send", {"to": "x"})
            entries = log.read_recent()
            self.assertEqual([e["outcome"] for e in entries], ["ok", "refused"])
            self.assertEqual(entries[0]["arguments"]["password"], "[redacted]")
            self.assertEqual(entries[0]["task_id"], "t1")
            self.assertEqual(entries[1]["error_code"], "approval_required")
            raw = (Path(tmp) / "audit.jsonl").read_text(encoding="utf-8")
            self.assertNotIn("hunter2", raw)

    def test_secret_values_redacted_even_under_plain_keys(self):
        self.assertEqual(redact("key sk-or-abcdefghijklmnop end"), "key [redacted] end")
        self.assertTrue(redact("x" * 500).endswith("(500 chars)"))

    def test_rotation_keeps_backups(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "audit.jsonl"
            log = AuditLog(path, max_bytes=400, backups=2)
            for i in range(40):
                log.record(tool="t", outcome="ok", n=i)
            self.assertTrue(path.with_name("audit.jsonl.1").exists())
            self.assertFalse(path.with_name("audit.jsonl.3").exists())
            for file in [path, path.with_name("audit.jsonl.1")]:
                for line in file.read_text(encoding="utf-8").splitlines():
                    json.loads(line)
            self.assertEqual(log.read_recent(1)[0]["n"], 39)


class RuntimeApprovalFlowTests(unittest.TestCase):
    """The voice flow and HUD buttons both go through approval tokens."""

    def setUp(self):
        import assistant1
        self.a = assistant1
        self.a.pending_confirmation = None

    def tearDown(self):
        self.a.pending_confirmation = None

    def _stage(self):
        with (
            patch.object(self.a, "classify_tool_intent", return_value=("shutdown", {})),
            patch.object(self.a, "local_tool_intent", return_value=None),
            patch.object(self.a, "speak"),
            patch.object(self.a, "notify_gui") as notify,
        ):
            self.a.handle_system_command("shut down", "voice")
        confirmation = notify.call_args.kwargs["confirmation"]
        return confirmation["approval_id"]

    def test_confirmation_event_carries_approval_id(self):
        approval_id = self._stage()
        self.assertRegex(approval_id, r"^[0-9a-f]{16}$")
        self.assertEqual(self.a.pending_confirmation[3], approval_id)

    def test_hud_approve_runs_with_that_token(self):
        approval_id = self._stage()
        with (
            patch.object(self.a.tool_registry, "run", return_value="ok") as run,
            patch.object(self.a, "speak"),
            patch.object(self.a, "notify_gui"),
        ):
            self.a._process_gui_control(
                {"type": "approval_decision", "approval_id": approval_id, "decision": "approve"}
            )
        run.assert_called_once_with("shutdown", {}, approval_token=approval_id)
        self.assertIsNone(self.a.pending_confirmation)

    def test_hud_wrong_id_does_nothing(self):
        self._stage()
        with (
            patch.object(self.a.tool_registry, "run") as run,
            patch.object(self.a, "speak"),
            patch.object(self.a, "notify_gui"),
        ):
            self.a._process_gui_control(
                {"type": "approval_decision", "approval_id": "0" * 16, "decision": "approve"}
            )
        run.assert_not_called()
        self.assertIsNotNone(self.a.pending_confirmation)

    def test_hud_deny_cancels(self):
        approval_id = self._stage()
        with (
            patch.object(self.a.tool_registry, "run") as run,
            patch.object(self.a, "speak") as speak,
            patch.object(self.a, "notify_gui"),
        ):
            self.a._process_gui_control(
                {"type": "approval_decision", "approval_id": approval_id, "decision": "deny"}
            )
        run.assert_not_called()
        speak.assert_called_with("Cancelled.")
        record = self.a.tool_registry.approval_manager.get(approval_id)
        self.assertEqual(record.state, "denied")

    def test_voice_yes_rejected_for_dangerous_then_hud_consumes_token(self):
        approval_id = self._stage()  # shutdown is dangerous
        with (
            patch.object(self.a, "speak"),
            patch.object(self.a, "notify_gui"),
            patch.object(self.a.tool_registry, "run", return_value="bye") as run,
        ):
            self.a.handle_system_command("yes", "voice")
            run.assert_not_called()
            self.assertIsNotNone(self.a.pending_confirmation)
            self.a._process_gui_control(
                {"type": "approval_decision", "approval_id": approval_id,
                 "decision": "approve"})
        run.assert_called_once()
        self.assertEqual(run.call_args.kwargs["approval_token"], approval_id)


if __name__ == "__main__":
    unittest.main()
