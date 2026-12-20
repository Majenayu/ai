"""Phase 2 M1/M4 HUD bridge: Approve/Deny sends only a well-formed approval
id; Cancel task and the plan panel snapshot pass through the bridge."""

import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from hud_bridge import HudBridge  # noqa: E402


def commands(directory):
    folder = Path(directory) / "sunday_commands"
    return [json.loads(p.read_text(encoding="utf-8")) for p in sorted(folder.glob("*.json"))]


class HudApprovalTests(unittest.TestCase):
    def test_decide_approval_sends_exact_id(self):
        with tempfile.TemporaryDirectory() as directory:
            bridge = HudBridge(directory)
            self.assertTrue(bridge.decide_approval("0123456789abcdef", "approve"))
            self.assertEqual(commands(directory), [
                {"type": "approval_decision", "approval_id": "0123456789abcdef", "decision": "approve"},
            ])

    def test_malformed_ids_and_decisions_are_not_sent(self):
        with tempfile.TemporaryDirectory() as directory:
            bridge = HudBridge(directory)
            for approval_id, decision in [
                ("", "approve"), ("xyz", "approve"), ("0123456789abcdef0", "approve"),
                ("0123456789ABCDEF", "approve"), ("0123456789abcdef", "maybe"),
            ]:
                self.assertFalse(bridge.decide_approval(approval_id, decision))
            self.assertEqual(commands(directory), [])

    def test_cancel_task_command(self):
        with tempfile.TemporaryDirectory() as directory:
            bridge = HudBridge(directory)
            self.assertTrue(bridge.cancel_task("abc"))
            self.assertEqual(commands(directory), [{"type": "cancel_task", "task_id": "abc"}])

    def test_poll_includes_task_snapshot(self):
        with tempfile.TemporaryDirectory() as directory:
            snapshot = {"task_id": "t1", "state": "running", "steps": [{"id": "s1", "state": "pending"}]}
            (Path(directory) / "sunday_task.json").write_text(json.dumps(snapshot), encoding="utf-8")
            bridge = HudBridge(directory)
            self.assertEqual(bridge.poll()["task"], snapshot)

    def test_poll_without_task_file(self):
        with tempfile.TemporaryDirectory() as directory:
            self.assertNotIn("task", HudBridge(directory).poll())


if __name__ == "__main__":
    unittest.main()
