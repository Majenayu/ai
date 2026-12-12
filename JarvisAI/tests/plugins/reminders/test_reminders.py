import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import Mock

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
from sunday.plugins import PluginContext
from sunday.plugins.loader import PluginManager
from sunday.plugins.scheduler import JobScheduler
from plugins.reminders import Plugin as RemindersPlugin


class RemindersPluginTests(unittest.TestCase):
    def test_time_recurring_snooze_alarm_timer_stopwatch_and_guards(self):
        with tempfile.TemporaryDirectory() as tmp:
            spoken = []
            scheduled = []
            ctx = PluginContext(
                "reminders",
                tmp,
                permissions={"notifications", "files", "location"},
                speak=spoken.append,
                schedule=lambda pid, jid, run_at, tool, args: (scheduled.append((jid, tool, args)), f"{pid}:{jid}")[1],
                cancel_job=lambda pid, jid: True,
            )
            plugin = RemindersPlugin()
            plugin.setup(ctx)

            r1 = plugin.handle("set_time_reminder", {"message": "Call Mom", "in_minutes": 5})
            self.assertTrue(r1.ok)
            self.assertEqual(len(scheduled), 1)

            snooze = plugin.handle("snooze_reminder", {"reminder_id": r1.data["reminder_id"], "minutes": 15})
            self.assertTrue(snooze.ok)

            loc_save = plugin.handle("set_location_reminder", {"place": "Home", "event": "arrive", "message": "Water plants"})
            self.assertTrue(loc_save.ok)
            loc_hit = plugin.handle("set_location_reminder", {"place": "Home", "event": "arrive", "check_only": True})
            self.assertIn("Water plants", loc_hit.speech)

            rec = plugin.handle("set_recurring_reminder", {"message": "Standup", "interval": "daily", "time_of_day": "09:00"})
            self.assertTrue(rec.ok)

            alarm = plugin.handle("manage_alarm", {"action": "set", "time_str": "07:00", "label": "Wake"})
            self.assertTrue(alarm.ok)
            listed = plugin.handle("manage_alarm", {"action": "list"})
            self.assertEqual(len(listed.data["alarms"]), 1)
            gentle = plugin.handle("gentle_wake_alarm", {"time_str": "07:15", "fade_minutes": 10})
            self.assertTrue(gentle.ok)

            t1 = plugin.handle("manage_timer", {"action": "start", "name": "pasta", "seconds": 300})
            t2 = plugin.handle("manage_timer", {"action": "start", "name": "tea", "seconds": 120})
            self.assertTrue(t1.ok and t2.ok)
            tlist = plugin.handle("manage_timer", {"action": "list"})
            self.assertEqual(len(tlist.data["timers"]), 2)
            self.assertTrue(plugin.handle("manage_timer", {"action": "cancel", "name": "tea"}).ok)

            self.assertTrue(plugin.handle("stopwatch_action", {"action": "start"}).ok)
            self.assertTrue(plugin.handle("stopwatch_action", {"action": "lap"}).ok)
            self.assertTrue(plugin.handle("stopwatch_action", {"action": "stop"}).ok)

            self.assertTrue(plugin.handle("set_bill_reminder", {"bill_name": "Electric", "due_date": "2026-12-20", "amount": 50}).ok)
            self.assertTrue(plugin.handle("set_trial_guard", {"service_name": "StreamPlus", "end_date": "2026-12-25"}).ok)
            self.assertTrue(plugin.handle("deadline_countdown", {"action": "set", "title": "Tax", "target_date": "2026-12-31"}).ok)
            self.assertTrue(plugin.handle("deadline_countdown", {"action": "check"}).ok)
            self.assertTrue(plugin.handle("set_pickup_reminder", {"item": "parcel", "at_iso": "2026-12-13T16:00:00"}).ok)

            fired = plugin.handle("fire_reminder", {"reminder_id": rec.data["reminder_id"]})
            self.assertIn("Standup", fired.speech)
            self.assertTrue(any("Standup" in s for s in spoken))

    def test_reminders_persist_across_restart_and_scheduler(self):
        with tempfile.TemporaryDirectory() as tmp:
            jobs_file = Path(tmp) / "jobs.json"
            s1 = JobScheduler(jobs_file, lambda *_a: None, start_worker=False)
            s1.schedule("reminders", "rem1", time.time() + 60, "fire_reminder", {"reminder_id": "rem1"})
            s2 = JobScheduler(jobs_file, lambda *_a: None, start_worker=False)
            self.assertEqual(len(s2.list_jobs("reminders")), 1)


if __name__ == "__main__":
    unittest.main()
