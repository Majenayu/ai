import sys
from pathlib import Path as _P
sys.path.insert(0, str(_P(__file__).resolve().parents[1]))
import json
import tempfile
import unittest
from pathlib import Path

from sunday.memory_service import (
    MemoryPausedError,
    MemoryService,
    SensitiveMemoryError,
)


class MemoryTestCase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.db = Path(self.tmp.name) / "memory.db"
        self.mem = MemoryService(self.db)
        self.addCleanup(self.mem.close)


class TestCrudAndIsolation(MemoryTestCase):
    def test_add_get_search(self):
        record = self.mem.add("alice", "Alice studies robotics in Mysuru",
                              tags=("study",))
        self.assertEqual(self.mem.get("alice", record.id).content, record.content)
        hits = self.mem.search("alice", "robotics")
        self.assertEqual([h.id for h in hits], [record.id])

    def test_profile_isolation(self):
        record = self.mem.add("alice", "Alice secret hobby is chessboxing")
        self.assertIsNone(self.mem.get("bob", record.id))
        self.assertEqual(self.mem.search("bob", "chessboxing"), [])
        self.assertEqual(self.mem.list_recent("bob"), [])
        self.assertFalse(self.mem.delete("bob", record.id))
        self.assertIsNotNone(self.mem.get("alice", record.id))

    def test_dedupe_normalised(self):
        first = self.mem.add("alice", "Likes filter coffee.")
        second = self.mem.add("alice", "  likes   filter coffee ")
        self.assertEqual(first.id, second.id)
        self.assertEqual(len(self.mem.list_recent("alice")), 1)

    def test_delete_and_export_and_delete_profile(self):
        keep = self.mem.add("alice", "Keeps a journal")
        drop = self.mem.add("alice", "Temporary note about trains")
        self.mem.add("bob", "Bob likes trains")
        self.assertTrue(self.mem.delete("alice", drop.id))
        exported = self.mem.export_profile("alice")
        self.assertEqual([m["id"] for m in exported["memories"]], [keep.id])
        self.assertEqual(self.mem.delete_profile("alice"), 1)
        self.assertEqual(self.mem.list_recent("alice"), [])
        self.assertEqual(len(self.mem.list_recent("bob")), 1)  # untouched

    def test_empty_and_sensitive_add_refused(self):
        with self.assertRaises(ValueError):
            self.mem.add("alice", "   ")
        with self.assertRaises(SensitiveMemoryError):
            self.mem.add("alice", "my password is hunter2")


class TestContradiction(MemoryTestCase):
    def test_same_subject_predicate_supersedes(self):
        old = self.mem.add("alice", "User lives in Mysuru", subject="user",
                           predicate="location", value="Mysuru")
        new = self.mem.add("alice", "User lives in Bengaluru", subject="user",
                           predicate="location", value="Bengaluru")
        self.assertEqual(new.supersedes_id, old.id)
        self.assertEqual(self.mem.get("alice", old.id).status, "superseded")
        self.assertEqual([r.id for r in self.mem.search("alice", "Mysuru")], [])
        self.assertEqual([r.id for r in self.mem.list_recent("alice")], [new.id])

    def test_explicit_supersede_keeps_audit(self):
        old = self.mem.add("alice", "Favourite editor is Vim")
        new = self.mem.supersede("alice", old.id, "Favourite editor is Neovim")
        self.assertEqual(new.supersedes_id, old.id)
        history = self.mem.list_recent("alice", include_superseded=True)
        self.assertEqual(len(history), 2)


class TestExtraction(MemoryTestCase):
    def test_proposal_requires_confirmation(self):
        proposals = self.mem.propose_from_text("alice", "I prefer filter coffee")
        self.assertTrue(proposals)
        self.assertEqual(self.mem.list_recent("alice"), [])  # nothing auto-saved
        record = self.mem.confirm_proposal("alice", proposals[0].id)
        self.assertIn("filter coffee", record.content)
        self.assertEqual(self.mem.list_proposals("alice"), [])

    def test_reject_proposal(self):
        proposals = self.mem.propose_from_text("alice", "I live in Mysuru")
        self.assertTrue(self.mem.reject_proposal("alice", proposals[0].id))
        self.assertEqual(self.mem.list_recent("alice"), [])

    def test_sensitive_never_saved(self):
        proposals = self.mem.propose_from_text(
            "alice", "remember that my password is hunter2")
        self.assertTrue(proposals)
        self.assertTrue(all(p.sensitive for p in proposals))
        for proposal in proposals:
            with self.assertRaises(SensitiveMemoryError):
                self.mem.confirm_proposal("alice", proposal.id)
        self.assertEqual(self.mem.list_recent("alice"), [])
        self.assertNotIn("hunter2", json.dumps(self.mem.export_profile("alice")))

    def test_favourite_extraction_predicate(self):
        proposals = self.mem.propose_from_text(
            "alice", "my favourite colour is blue")
        match = [p for p in proposals if p.predicate == "favorite:colour"]
        self.assertTrue(match)
        self.assertEqual(match[0].value, "blue")


class TestRetrievalPauseImportBackup(MemoryTestCase):
    def test_context_cap(self):
        for i in range(10):
            self.mem.add("alice", f"Robotics project note number {i} " + "x" * 80)
        context = self.mem.build_context("alice", "robotics", max_chars=200)
        self.assertLessEqual(len(context), 200)
        self.assertIn("Robotics", context)
        token_capped = self.mem.build_context(
            "alice", "robotics", max_chars=5000, max_tokens=10)
        self.assertLessEqual(len(token_capped), 40)

    def test_pause_blocks_writes_not_reads(self):
        self.mem.add("alice", "Existing fact about astronomy")
        self.mem.set_paused("alice", True)
        self.assertTrue(self.mem.is_paused("alice"))
        with self.assertRaises(MemoryPausedError):
            self.mem.add("alice", "New fact")
        with self.assertRaises(MemoryPausedError):
            self.mem.propose_from_text("alice", "I prefer tea")
        self.assertTrue(self.mem.search("alice", "astronomy"))
        self.mem.set_paused("alice", False)
        self.mem.add("alice", "New fact after resume")

    def test_import_memories_and_chat_history(self):
        report = self.mem.import_json("alice", {
            "memories": ["Plays the veena", {"content": "Plays the veena"},
                         {"text": "Studies signal processing"}],
            "chat_history": [
                {"role": "user", "content": "I prefer masala tea"},
                {"role": "assistant", "content": "I prefer being ignored"},
            ],
        })
        self.assertEqual(report.memories_imported, 2)
        self.assertEqual(report.memories_deduplicated, 1)
        self.assertGreaterEqual(report.proposals_created, 1)
        # Chat history became proposals only, not saved memories.
        self.assertEqual(self.mem.search("alice", "masala"), [])
        self.assertTrue(self.mem.list_proposals("alice"))

    def test_import_from_file(self):
        path = Path(self.tmp.name) / "old.json"
        path.write_text(json.dumps(["Old memory about cycling"]), encoding="utf-8")
        report = self.mem.import_json("alice", path)
        self.assertEqual(report.memories_imported, 1)

    def test_backup_and_restore(self):
        self.mem.add("alice", "Fact before backup about monsoons")
        backup = Path(self.tmp.name) / "backup.db"
        self.mem.backup(backup)
        self.mem.add("alice", "Fact after backup about eclipses")
        self.mem.restore(backup)
        self.assertTrue(self.mem.search("alice", "monsoons"))
        self.assertEqual(self.mem.search("alice", "eclipses"), [])

    def test_restore_rejects_garbage(self):
        bad = Path(self.tmp.name) / "bad.db"
        bad.write_bytes(b"not a database at all")
        with self.assertRaises(Exception):
            self.mem.restore(bad)

    def test_summary_and_entity_resolution(self):
        self.mem.add("alice", "Evalify Platform launch went well",
                     subject="Evalify Platform", predicate="status",
                     value="launched")
        self.mem.add("alice", "Drinks coffee", kind="preference")
        summary = self.mem.summarize("alice")
        self.assertIn("2 active memories", summary)
        self.assertEqual(self.mem.resolve_entity("alice", "it"), "Evalify Platform")
        self.assertIsNone(self.mem.resolve_entity("bob", "it"))


if __name__ == "__main__":
    unittest.main()
