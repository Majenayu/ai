"""Approvals audit: confirm/dangerous tools only run via ApprovalManager."""
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from sunday.plugins.base import PluginResult
from sunday.plugins.registry import PluginRegistry, ToolError, ToolSpec, build_registry
from sunday.security.approvals import ApprovalManager


class FakeClock:
    def __init__(self):
        self.now = 1000.0

    def __call__(self):
        return self.now

    def advance(self, seconds):
        self.now += seconds


def make_registry(clock=None, risk="confirm"):
    calls = []
    manager = ApprovalManager(clock=clock) if clock else ApprovalManager()
    registry = PluginRegistry(approval_manager=manager)

    def run(**kwargs):
        calls.append(kwargs)
        return PluginResult(True, "done", "done")

    registry.register(ToolSpec(
        name="write_thing", description="write", risk=risk,
        parameters={"type": "object", "properties": {
            "path": {"type": "string"}}, "required": ["path"],
            "additionalProperties": False},
        run=run, plugin_id="computer"))
    return registry, calls


class RegistryApprovalTests(unittest.TestCase):
    def test_confirm_tool_without_approval_does_not_execute(self):
        registry, calls = make_registry()
        with self.assertRaises(ToolError) as ctx:
            registry.execute("write_thing", {"path": "a.txt"})
        self.assertEqual(ctx.exception.code, "approval_required")
        self.assertEqual(calls, [])

    def test_bare_spoken_confirmation_rejected_nothing_pending(self):
        registry, calls = make_registry()
        with self.assertRaises(ToolError) as ctx:
            registry.execute("write_thing", {"path": "a.txt"},
                             spoken_confirmation=True)
        self.assertEqual(ctx.exception.code, "approval_invalid")
        self.assertEqual(calls, [])

    def test_spoken_yes_settles_only_matching_pending(self):
        registry, calls = make_registry()
        registry.request_approval("write_thing", {"path": "other.txt"})
        with self.assertRaises(ToolError):
            registry.execute("write_thing", {"path": "a.txt"},
                             spoken_confirmation=True)
        self.assertEqual(calls, [])
        registry.request_approval("write_thing", {"path": "a.txt"})
        result = registry.execute("write_thing", {"path": "a.txt"},
                                  spoken_confirmation=True)
        self.assertTrue(result.ok)
        self.assertEqual(calls, [{"path": "a.txt"}])
        # single-use: a second bare yes finds nothing pending for it
        with self.assertRaises(ToolError):
            registry.execute("write_thing", {"path": "a.txt"},
                             spoken_confirmation=True)
        self.assertEqual(len(calls), 1)

    def test_token_flow_consumes_once(self):
        registry, calls = make_registry()
        record = registry.request_approval("write_thing", {"path": "a.txt"})
        ok, _ = registry.approval_manager.approve(record.approval_id, "hud")
        self.assertTrue(ok)
        result = registry.execute("write_thing", {"path": "a.txt"},
                                  approval_token=record.approval_id)
        self.assertEqual(result.approval_id, record.approval_id)
        with self.assertRaises(ToolError):
            registry.execute("write_thing", {"path": "a.txt"},
                             approval_token=record.approval_id)
        self.assertEqual(len(calls), 1)

    def test_dangerous_rejects_voice_only_approval(self):
        registry, calls = make_registry(risk="dangerous")
        record = registry.request_approval("write_thing", {"path": "a.txt"})
        ok, message = registry.approval_manager.approve(record.approval_id, "voice")
        self.assertFalse(ok)
        self.assertIn("HUD", message)
        with self.assertRaises(ToolError):
            registry.execute("write_thing", {"path": "a.txt"},
                             spoken_confirmation=True)
        self.assertEqual(calls, [])
        ok, _ = registry.approval_manager.approve(record.approval_id, "hud")
        self.assertTrue(ok)
        self.assertTrue(registry.execute(
            "write_thing", {"path": "a.txt"},
            approval_token=record.approval_id).ok)
        self.assertEqual(len(calls), 1)

    def test_expired_approval_rejected_fake_clock(self):
        clock = FakeClock()
        registry, calls = make_registry(clock=clock)
        record = registry.request_approval("write_thing", {"path": "a.txt"},
                                           expiry_seconds=30)
        registry.approval_manager.approve(record.approval_id, "hud")
        clock.advance(31)
        with self.assertRaises(ToolError) as ctx:
            registry.execute("write_thing", {"path": "a.txt"},
                             approval_token=record.approval_id)
        self.assertEqual(ctx.exception.code, "approval_invalid")
        self.assertEqual(calls, [])

    def test_enforce_flag_cannot_disable_approvals(self):
        registry = PluginRegistry(enforce_confirmations=False)
        calls = []
        registry.register(ToolSpec(
            name="write_thing", description="w", risk="confirm",
            parameters={"type": "object", "properties": {}, "required": [],
                        "additionalProperties": False},
            run=lambda: calls.append(1) or PluginResult(True, "x", "x")))
        with self.assertRaises(ToolError):
            registry.execute("write_thing", {})
        self.assertEqual(calls, [])

    def test_build_registry_enforces_approvals(self):
        def registrar(registry):
            registry.register(ToolSpec(
                name="write_thing", description="w", risk="dangerous",
                parameters={"type": "object", "properties": {}, "required": [],
                            "additionalProperties": False},
                run=lambda: PluginResult(True, "x", "x")))
        registry = build_registry(registrar)
        with self.assertRaises(ToolError):
            registry.execute("write_thing", {})

    def test_computer_write_tools_go_through_manager_consume(self):
        """Real computer plugin create_scoped_file via registry + token."""
        from sunday.plugins import PluginContext
        from plugins.computer import Plugin as ComputerPlugin
        with tempfile.TemporaryDirectory() as tmp:
            docs = Path(tmp) / "docs"
            docs.mkdir()
            plugin = ComputerPlugin()
            plugin.setup(PluginContext(
                "computer", tmp, permissions={"files", "network", "system"}))
            registry = PluginRegistry()
            for name, spec in plugin.skills.items():
                registry.register(ToolSpec(
                    name=name, description=spec.description,
                    parameters=spec.parameters, risk=spec.risk,
                    permissions=spec.permissions, plugin_id="computer",
                    run=lambda _n=name, **kw: plugin.handle(_n, kw)))
            args = {"path": "note.txt", "content": "hi\n"}
            with patch.dict(os.environ, {"SUNDAY_COMPUTER_ROOTS": str(docs)}):
                with self.assertRaises(ToolError):
                    registry.execute("create_scoped_file", args)
                self.assertFalse((docs / "note.txt").exists())
                with self.assertRaises(ToolError):
                    registry.execute("create_scoped_file", args,
                                     spoken_confirmation=True)
                self.assertFalse((docs / "note.txt").exists())
                record = registry.request_approval("create_scoped_file", args)
                registry.approval_manager.approve(record.approval_id, "hud")
                result = registry.execute("create_scoped_file", args,
                                          approval_token=record.approval_id)
                self.assertTrue(result.ok)
                self.assertEqual((docs / "note.txt").read_bytes(), b"hi\n")


if __name__ == "__main__":
    unittest.main()


class NestedLegacyRegistryTests(unittest.TestCase):
    def test_inner_registry_runs_only_outer_approved_call(self):
        inner = PluginRegistry()
        calls = []
        inner.register(ToolSpec(
            name="send_email_draft", description="d",
            parameters={"type": "object",
                        "properties": {"value": {"type": "integer"}},
                        "required": ["value"], "additionalProperties": False},
            run=lambda **kw: calls.append(kw) or "sent",
            risk="dangerous"))
        outer = PluginRegistry()
        outer.register(ToolSpec(
            name="send_email_draft", description="d",
            parameters={"type": "object",
                        "properties": {"value": {"type": "integer"}},
                        "required": ["value"], "additionalProperties": False},
            run=lambda **kw: inner.run("send_email_draft", kw),
            risk="dangerous"))
        # Direct inner call without outer approval: refused.
        with self.assertRaises(ToolError):
            inner.run("send_email_draft", {"value": 1})
        self.assertEqual(calls, [])
        # Outer HUD-approved call: inner executes exactly that call.
        rec = outer.request_approval("send_email_draft", {"value": 1})
        outer.approval_manager.approve(rec.approval_id, "hud")
        outer.run("send_email_draft", {"value": 1},
                  approval_token=rec.approval_id)
        self.assertEqual(calls, [{"value": 1}])
