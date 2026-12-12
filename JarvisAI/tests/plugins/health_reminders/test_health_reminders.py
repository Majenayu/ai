import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
from sunday.plugins import PluginContext
from plugins.health_reminders import Plugin as HealthRemindersPlugin


class HealthRemindersPluginTests(unittest.TestCase):
    def test_medicine_water_posture_eye_care_and_reschedule(self):
        with tempfile.TemporaryDirectory() as tmp:
            spoken = []
            scheduled = []
            ctx = PluginContext(
                "health_reminders",
                tmp,
                permissions={"notifications", "files"},
                speak=spoken.append,
                schedule=lambda pid, jid, run_at, tool, args: (scheduled.append(jid), f"{pid}:{jid}")[1],
                cancel_job=lambda pid, jid: True,
            )
            plugin = HealthRemindersPlugin()
            plugin.setup(ctx)

            med = plugin.handle("medicine_reminder", {"action": "set", "medicine": "Vitamin D", "time_of_day": "08:00", "dosage": "1000 IU"})
            self.assertTrue(med.ok)
            self.assertTrue(plugin.handle("medicine_reminder", {"action": "taken", "medicine": "Vitamin D"}).ok)

            self.assertTrue(plugin.handle("water_reminder", {"action": "start", "interval_minutes": 60}).ok)
            w = plugin.handle("water_reminder", {"action": "log", "cups": 2})
            self.assertEqual(w.data["cups"], 2)

            self.assertTrue(plugin.handle("posture_reminder", {"action": "start", "interval_minutes": 45}).ok)
            self.assertTrue(plugin.handle("eye_care_reminder", {"action": "start", "interval_minutes": 20}).ok)

            fired = plugin.handle("fire_health_alert", {"alert_id": "eye_care_20_20_20"})
            self.assertIn("20-20-20", fired.speech)
            self.assertTrue(any("20-20-20" in item for item in spoken))


if __name__ == "__main__":
    unittest.main()
