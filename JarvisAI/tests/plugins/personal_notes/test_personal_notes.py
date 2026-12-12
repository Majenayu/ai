import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
from sunday.plugins import PluginContext
from plugins.personal_notes import Plugin as PersonalNotesPlugin


class PersonalNotesPluginTests(unittest.TestCase):
    def test_notes_search_clean_journal_and_memory_lane(self):
        with tempfile.TemporaryDirectory() as tmp:
            ctx = PluginContext("personal_notes", tmp, permissions={"files"})
            plugin = PersonalNotesPlugin()
            plugin.setup(ctx)

            n1 = plugin.handle("take_voice_note", {"title": "Project ideas", "content": "um build solar tracker and also like order sensors", "tags": ["hardware"]})
            self.assertTrue(n1.ok)
            found = plugin.handle("search_notes", {"tag": "hardware"})
            self.assertEqual(len(found.data["notes"]), 1)

            cleaned = plugin.handle("clean_note", {"note_id": n1.data["note_id"]})
            self.assertTrue(cleaned.ok)
            self.assertEqual(len(cleaned.data["bullets"]), 2)

            prompt = plugin.handle("journal_entry", {"action": "prompt"})
            self.assertTrue(prompt.ok)
            self.assertTrue(plugin.handle("journal_entry", {"action": "write", "entry": "Great hike last year!", "entry_date": "2025-12-12"}).ok)
            memories = plugin.handle("memory_lane", {"reference_date": "2026-12-12"})
            self.assertEqual(len(memories.data["memories"]), 1)
            self.assertIn("Great hike last year!", memories.speech)


if __name__ == "__main__":
    unittest.main()
