import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
from sunday.plugins import PluginContext
from plugins.habits import Plugin as HabitsPlugin


class HabitsPluginTests(unittest.TestCase):
    def test_goals_habits_streaks_pomodoro_and_sleep_coach(self):
        with tempfile.TemporaryDirectory() as tmp:
            spoken = []
            ctx = PluginContext(
                "habits",
                tmp,
                permissions={"notifications", "files"},
                speak=spoken.append,
                schedule=lambda pid, jid, run_at, tool, args: f"{pid}:{jid}",
                cancel_job=lambda pid, jid: True,
            )
            plugin = HabitsPlugin()
            plugin.setup(ctx)

            self.assertTrue(plugin.handle("manage_goals", {"action": "add", "title": "Run 5k"}).ok)
            prog = plugin.handle("manage_goals", {"action": "progress", "title": "Run 5k", "percent": 50})
            self.assertIn("50%", prog.speech)

            self.assertTrue(plugin.handle("track_habit", {"action": "add", "name": "Meditate"}).ok)
            c1 = plugin.handle("track_habit", {"action": "checkin", "name": "Meditate", "checkin_date": "2026-12-10"})
            c2 = plugin.handle("track_habit", {"action": "checkin", "name": "Meditate", "checkin_date": "2026-12-11"})
            self.assertEqual(c1.data["streak"], 1)
            self.assertEqual(c2.data["streak"], 2)

            pomo = plugin.handle("pomodoro_timer", {"action": "start", "work_minutes": 25, "break_minutes": 5, "task": "Code"})
            self.assertTrue(pomo.ok)
            done_work = plugin.handle("pomodoro_timer", {"action": "phase_done", "phase": "work"})
            self.assertIn("break", done_work.speech.lower())
            self.assertTrue(plugin.handle("pomodoro_timer", {"action": "stop"}).ok)

            sleep = plugin.handle("sleep_coach", {"wake_time": "06:30", "fall_asleep_minutes": 15})
            self.assertEqual(sleep.data["bedtimes"][0]["bedtime"], "21:15")


if __name__ == "__main__":
    unittest.main()
