import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
from sunday.plugins import PluginContext
from sunday.plugins.registry import PluginRegistry, ToolError, ToolSpec
from plugins.briefings import Plugin as BriefingsPlugin


class BriefingsPluginTests(unittest.TestCase):
    def test_briefings_routines_work_mode_blocker_and_planners(self):
        with tempfile.TemporaryDirectory() as tmp:
            ctx = PluginContext("briefings", tmp, permissions={"network", "system", "notifications", "files"})
            plugin = BriefingsPlugin()
            plugin.setup(ctx)

            fake_weather = Mock(status_code=200, json=lambda: {"current_weather": {"temperature": 24.5, "windspeed": 8}})
            with patch("plugins.briefings.skills.requests.get", return_value=fake_weather):
                morning = plugin.handle("morning_briefing", {"location_name": "Bengaluru", "schedule_items": ["Standup"]})
            self.assertIn("24.5", morning.speech)

            self.assertTrue(plugin.handle("evening_briefing", {"completed": ["Tests"], "tomorrow": ["Demo"]}).ok)
            self.assertTrue(plugin.handle("weekly_planner", {"goals": ["Exercise", "Read"]}).ok)

            blk = plugin.handle("distraction_blocker", {"action": "start", "duration_minutes": 25})
            self.assertTrue(blk.data["active"])
            self.assertNotIn("vscode", blk.data["blocked_items"])
            self.assertTrue(plugin.handle("distraction_blocker", {"action": "stop"}).ok)

            self.assertTrue(plugin.handle("run_routine", {"action": "save", "name": "good morning", "steps": ["Briefing", "Coffee"]}).ok)
            self.assertTrue(plugin.handle("run_routine", {"action": "run", "name": "good morning"}).ok)

            work = plugin.handle("start_work_mode", {"apps": ["chrome", "vscode", "terminal"], "dry_run": True})
            self.assertEqual(work.data["apps"], ["chrome", "vscode", "terminal"])

            self.assertTrue(plugin.handle("bedtime_routine", {"dim_level": 15, "dry_run": True}).ok)
            self.assertTrue(plugin.handle("plan_party", {"title": "New Year", "guests": ["Sam", "Lee"], "budget": 200}).ok)
            self.assertTrue(plugin.handle("energy_planner", {"tasks": ["Architecture", "Emails"]}).ok)
            self.assertTrue(plugin.handle("plan_anniversary", {"person": "Alex", "anniversary_date": "2027-01-15"}).ok)

    def test_send_invitation_requires_spoken_confirmation(self):
        with tempfile.TemporaryDirectory() as tmp:
            ctx = PluginContext("briefings", tmp, permissions={"network", "system", "notifications", "files"})
            plugin = BriefingsPlugin()
            plugin.setup(ctx)
            registry = PluginRegistry(enforce_confirmations=True)
            registry.register(ToolSpec(
                name="send_invitation",
                description="Send invites",
                parameters={
                    "type": "object",
                    "properties": {
                        "event_title": {"type": "string"},
                        "guests": {"type": "array", "items": {"type": "string"}},
                    },
                    "required": ["event_title", "guests"],
                    "additionalProperties": False,
                },
                run=lambda **kw: plugin.handle("send_invitation", kw),
                requires_confirmation=True,
                risk="confirm",
            ))
            with self.assertRaisesRegex(ToolError, "spoken confirmation"):
                registry.run("send_invitation", {"event_title": "Party", "guests": ["Sam"]})
            registry.request_approval("send_invitation", {"event_title": "Party", "guests": ["Sam"]})
            res = registry.execute("send_invitation", {"event_title": "Party", "guests": ["Sam"]}, spoken_confirmation=True)
            self.assertTrue(res.ok)
            rsvp = plugin.handle("track_invitation_rsvp", {"event_title": "Party", "guest": "Sam", "status": "accepted"})
            self.assertEqual(rsvp.data["rsvps"]["Sam"], "accepted")


if __name__ == "__main__":
    unittest.main()
