"""Phase 1 reliability tests: 0023, 0043, 0069, scheduler, harness status."""
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from sunday.plugins import PluginContext
from sunday.plugins.scheduler import JobScheduler
from plugins.personal_notes import Plugin as NotesPlugin
from plugins.memory import Plugin as MemoryPlugin
from plugins.utilities import Plugin as UtilitiesPlugin


class SchedulerTests(unittest.TestCase):
    def test_success_removes_only_after_run(self):
        with tempfile.TemporaryDirectory() as tmp:
            calls = []
            sched = JobScheduler(Path(tmp) / "jobs.json",
                                 lambda p, t, a: calls.append(t),
                                 start_worker=False, clock=lambda: 1000)
            sched.schedule("reminders", "1", 900, "remind", {})
            self.assertEqual(sched.run_due(1000)["succeeded"], 1)
            self.assertEqual(calls, ["remind"])
            self.assertEqual(sched.list_jobs(), [])

    def test_failure_retries_with_backoff_then_fails(self):
        with tempfile.TemporaryDirectory() as tmp:
            def boom(p, t, a):
                raise RuntimeError("boom")
            sched = JobScheduler(Path(tmp) / "jobs.json", boom,
                                 start_worker=False, max_attempts=2,
                                 backoff_seconds=10)
            sched.schedule("r", "2", 1000, "t", {})
            self.assertEqual(sched.run_due(1000)["retried"], 1)
            job = sched.list_jobs()[0]
            self.assertEqual((job["attempts"], job["run_at"]), (1, 1010))
            self.assertEqual(sched.run_due(1010)["failed"], 1)
            self.assertEqual(sched.list_jobs()[0]["status"], "failed")

    def test_missed_while_off_notifies_once_and_does_not_run(self):
        with tempfile.TemporaryDirectory() as tmp:
            notified, ran = [], []
            sched = JobScheduler(Path(tmp) / "jobs.json",
                                 lambda p, t, a: ran.append(t),
                                 start_worker=False, missed_grace_seconds=60,
                                 notify_missed=notified.append)
            sched.schedule("r", "3", 0, "t", {})
            self.assertEqual(sched.run_due(10000)["missed"], 1)
            self.assertEqual(ran, [])
            self.assertEqual(len(notified), 1)
            self.assertEqual(sched.run_due(20000)["missed"], 0)


class Phase1ToolTests(unittest.TestCase):
    def test_clean_note_keeps_meaningful_words_and_reads_points(self):
        with tempfile.TemporaryDirectory() as tmp:
            plugin = NotesPlugin()
            plugin.setup(PluginContext("personal_notes", tmp, permissions={"files"}))
            res = plugin.handle("clean_note", {
                "text": "Um, call Sam about the plan I like. Then actually send the report."})
            self.assertTrue(res.ok)
            self.assertIn("Call Sam", res.speech)
            self.assertIn("like", res.display.casefold())
            self.assertIn("actually", res.display.casefold())

    def test_password_manager_missing_is_needs_setup(self):
        with tempfile.TemporaryDirectory() as tmp:
            plugin = MemoryPlugin()
            plugin.setup(PluginContext("memory", tmp, permissions={"system", "files"}))
            with patch("plugins.memory.skills._find_password_manager", return_value=None):
                res = plugin.handle("open_password_manager", {"manager": "keepassxc"})
            self.assertFalse(res.ok)
            self.assertTrue(res.data.get("needs_setup"))
            self.assertIn("not installed", res.speech)

    def test_thesaurus_mocked_api_and_offline_fallback(self):
        with tempfile.TemporaryDirectory() as tmp:
            plugin = UtilitiesPlugin()
            plugin.setup(PluginContext("utilities", tmp, permissions={"network"}))
            resp = Mock(status_code=200, json=lambda: [{"meanings": [
                {"synonyms": ["succinct", "brief", "brief"],
                 "antonyms": ["verbose"], "definitions": []}]}])
            with patch("plugins.utilities.skills.requests.get", return_value=resp):
                res = plugin.handle("thesaurus_lookup", {"word": "concise"})
            self.assertEqual(res.data["synonyms"], ["succinct", "brief"])
            self.assertEqual(res.data["source"], "online dictionary")
            with patch("plugins.utilities.skills.requests.get",
                       side_effect=Exception("offline")):
                # _dictionary_api catches RequestException only; patch it directly
                with patch("plugins.utilities.skills._dictionary_api", return_value=None):
                    res = plugin.handle("thesaurus_lookup", {"word": "concise"})
            self.assertTrue(res.ok)
            self.assertEqual(res.data["source"], "offline fallback")
            self.assertIn("brief", res.speech)


if __name__ == "__main__":
    unittest.main()
