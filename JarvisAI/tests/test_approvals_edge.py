"""Approval edge cases: denial, mismatch, kill switch, shim, concurrency."""
import sys
import threading
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from sunday.plugins.base import PluginResult
from sunday.plugins.registry import PluginRegistry, ToolError, ToolSpec
from sunday.security.approvals import ApprovalCompatibilityShim, ApprovalManager
from tests.test_registry_approvals import FakeClock, make_registry


class ApprovalEdgeTests(unittest.TestCase):
    def test_denied_approval_cannot_execute(self):
        registry, calls = make_registry()
        record = registry.request_approval("write_thing", {"path": "a.txt"})
        registry.approval_manager.deny(record.approval_id, "hud")
        with self.assertRaises(ToolError):
            registry.execute("write_thing", {"path": "a.txt"},
                             approval_token=record.approval_id)
        self.assertEqual(calls, [])

    def test_wrong_arguments_and_wrong_tool_rejected(self):
        registry, calls = make_registry()
        record = registry.request_approval("write_thing", {"path": "a.txt"})
        registry.approval_manager.approve(record.approval_id, "hud")
        with self.assertRaises(ToolError):
            registry.execute("write_thing", {"path": "b.txt"},
                             approval_token=record.approval_id)
        self.assertEqual(calls, [])
        # token still usable for the exact approved call
        self.assertTrue(registry.execute(
            "write_thing", {"path": "a.txt"},
            approval_token=record.approval_id).ok)

    def test_forged_token_rejected(self):
        registry, calls = make_registry()
        with self.assertRaises(ToolError) as ctx:
            registry.execute("write_thing", {"path": "a.txt"},
                             approval_token="deadbeefdeadbeef")
        self.assertEqual(ctx.exception.code, "approval_invalid")
        self.assertEqual(calls, [])

    def test_kill_switch_cancels_pending_and_blocks(self):
        registry, calls = make_registry()
        record = registry.request_approval("write_thing", {"path": "a.txt"})
        registry.approval_manager.approve(record.approval_id, "hud")
        registry.set_kill_switch(True)
        with self.assertRaises(ToolError):
            registry.execute("write_thing", {"path": "a.txt"},
                             approval_token=record.approval_id)
        self.assertEqual(calls, [])

    def test_channel_mismatch_rejected(self):
        manager = ApprovalManager()
        record = manager.create("t", {}, "confirm", "hud")
        ok, _ = manager.approve(record.approval_id, "voice")
        self.assertFalse(ok)
        ok, _ = manager.approve(record.approval_id, "hud")
        self.assertTrue(ok)

    def test_shim_voice_yes_without_pending_fails(self):
        shim = ApprovalCompatibilityShim(ApprovalManager())
        ok, message = shim.voice_yes()
        self.assertFalse(ok)
        self.assertIn("no pending", message)

    def test_shim_dangerous_voice_yes_fails(self):
        manager = ApprovalManager()
        shim = ApprovalCompatibilityShim(manager)
        ok, token = shim.request_approval("shutdown", {}, "dangerous", "both")
        self.assertTrue(ok)
        ok, message = shim.voice_yes()
        self.assertFalse(ok)
        self.assertIn("HUD", message)
        self.assertEqual(manager.get(token).state, "pending")

    def test_concurrent_consume_only_one_wins(self):
        clock = FakeClock()
        registry, calls = make_registry(clock=clock)
        record = registry.request_approval("write_thing", {"path": "a.txt"})
        registry.approval_manager.approve(record.approval_id, "hud")
        outcomes = []

        def attempt():
            try:
                registry.execute("write_thing", {"path": "a.txt"},
                                 approval_token=record.approval_id)
                outcomes.append("ok")
            except ToolError:
                outcomes.append("rejected")

        threads = [threading.Thread(target=attempt) for _ in range(8)]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join()
        self.assertEqual(outcomes.count("ok"), 1)
        self.assertEqual(len(calls), 1)


if __name__ == "__main__":
    unittest.main()
