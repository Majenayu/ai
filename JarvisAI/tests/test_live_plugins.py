"""Live wiring tests: unified_memory + computer plugins, HUD panels, manifests."""
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from sunday.plugins import PluginContext
from sunday.plugins.manifest import validate_manifest
from plugins.unified_memory import Plugin as MemoryPlugin
from plugins.computer import Plugin as ComputerPlugin

ROOT = Path(__file__).resolve().parents[1]


class ManifestTests(unittest.TestCase):
    def test_new_plugin_manifests_validate_with_panels(self):
        for plugin_id, panel_tool in (("unified_memory", "list_unified_memories"),
                                      ("computer", "upgrade_status")):
            data = json.loads((ROOT / "plugins" / plugin_id / "plugin.json")
                              .read_text(encoding="utf-8"))
            manifest = validate_manifest(data, {"PERSONAL ASSISTANT & ORGANIZER"})
            self.assertEqual(manifest.id, plugin_id)
            self.assertEqual(len(manifest.tools), 8)
            self.assertEqual(manifest.panels[0]["data_tool"], panel_tool)


class UnifiedMemoryPluginTests(unittest.TestCase):
    def test_remember_search_list_pause_forget(self):
        with tempfile.TemporaryDirectory() as tmp:
            plugin = MemoryPlugin()
            plugin.setup(PluginContext("unified_memory", tmp, permissions={"files"}))
            res = plugin.handle("remember_unified", {"content": "Majen prefers tea"})
            self.assertTrue(res.ok)
            memory_id = res.data["memory_id"]
            found = plugin.handle("search_unified_memory", {"query": "tea"})
            self.assertIn("tea", found.speech)
            listed = plugin.handle("list_unified_memories", {})
            self.assertEqual(len(listed.data["items"]), 1)
            sensitive = plugin.handle("remember_unified",
                                      {"content": "my password is hunter2"})
            self.assertFalse(sensitive.ok)
            plugin.handle("pause_unified_memory", {"paused": True})
            blocked = plugin.handle("remember_unified", {"content": "likes coffee"})
            self.assertFalse(blocked.ok)
            plugin.handle("pause_unified_memory", {"paused": False})
            deleted = plugin.handle("forget_unified_memory", {"memory_id": memory_id})
            self.assertTrue(deleted.ok)
            self.assertEqual(plugin.handle("list_unified_memories", {}).data["items"], [])


class ComputerPluginTests(unittest.TestCase):
    def test_scoped_files_and_upgrade_status(self):
        with tempfile.TemporaryDirectory() as tmp:
            docs = Path(tmp) / "docs"
            docs.mkdir()
            (docs / "report.txt").write_text("hello report\n", encoding="utf-8")
            (docs / ".env").write_text("SECRET=1\n", encoding="utf-8")
            plugin = ComputerPlugin()
            plugin.setup(PluginContext("computer", tmp,
                                       permissions={"files", "network", "system"}))
            with patch.dict(os.environ, {"SUNDAY_COMPUTER_ROOTS": str(docs)}):
                listed = plugin.handle("list_scoped_files", {})
                names = [i["name"] for i in listed.data["items"]]
                self.assertIn("report.txt", names)
                self.assertNotIn(".env", names)
                read = plugin.handle("read_scoped_file", {"path": "report.txt"})
                self.assertIn("hello report", read.display)
                denied = plugin.handle("read_scoped_file", {"path": ".env"})
                self.assertFalse(denied.ok)
                created = plugin.handle("create_scoped_file",
                                        {"path": "note.txt", "content": "buy milk\n"})
                self.assertTrue(created.ok)
                self.assertEqual((docs / "note.txt").read_bytes(), b"buy milk\n")
                status = plugin.handle("upgrade_status", {})
                self.assertTrue(status.ok)
                self.assertTrue(status.data["agents"])
                self.assertIn(str(docs.resolve()), status.data["computer_roots"])


if __name__ == "__main__":
    unittest.main()
