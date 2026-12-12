import sqlite3
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
from sunday.plugins import PluginContext
from plugins.memory import Plugin as MemoryPlugin


class MemoryPluginTests(unittest.TestCase):
    def test_birthdays_contacts_facts_items_expiry_and_password_launcher(self):
        with tempfile.TemporaryDirectory() as tmp:
            ctx = PluginContext("memory", tmp, permissions={"files", "system", "notifications"})
            plugin = MemoryPlugin()
            plugin.setup(ctx)

            self.assertTrue(plugin.handle("birthday_keeper", {"action": "add", "name": "Sam", "date_str": "1995-05-12"}).ok)
            self.assertTrue(plugin.handle("manage_contacts", {"action": "save", "name": "Sam", "email": "sam@example.com", "note": "hiking"}).ok)
            self.assertIn("hiking", plugin.handle("gift_advisor", {"person": "Sam"}).speech)

            self.assertTrue(plugin.handle("relationship_memory", {"action": "save", "person": "Sam", "relation": "College friend"}).ok)
            self.assertIn("College friend", plugin.handle("relationship_memory", {"action": "recall", "person": "Sam"}).speech)

            self.assertTrue(plugin.handle("fact_memory", {"action": "save", "key": "wifi", "value": "guest-net"}).ok)
            self.assertTrue(plugin.handle("forget_memory", {"key": "wifi"}).ok)
            self.assertFalse(plugin.handle("fact_memory", {"action": "recall", "key": "wifi"}).ok)

            self.assertTrue(plugin.handle("item_location_memory", {"action": "save", "item": "keys", "location": "hallway bowl"}).ok)
            self.assertIn("hallway bowl", plugin.handle("item_location_memory", {"action": "recall", "item": "keys"}).speech)

            pm = plugin.handle("open_password_manager", {"manager": "keepassxc", "dry_run": True})
            self.assertTrue(pm.ok)
            self.assertIn("never reads or stores", pm.speech)

            self.assertTrue(plugin.handle("document_expiry_keeper", {"action": "add", "doc_name": "Passport", "expiry_date": "2026-12-20", "lead_days": 30}).ok)
            chk = plugin.handle("document_expiry_keeper", {"action": "check"})
            self.assertEqual(len(chk.data["expiring"]), 1)

    def test_document_vault_stores_only_encrypted_data(self):
        with tempfile.TemporaryDirectory() as tmp:
            ctx = PluginContext("memory", tmp, permissions={"files", "system", "notifications"})
            plugin = MemoryPlugin()
            plugin.setup(ctx)

            secret_text = "SENSITIVE_PASSPORT_NUMBER_998877"
            stored = plugin.handle("document_vault", {
                "action": "store",
                "doc_name": "Passport Scan",
                "content": secret_text,
                "passphrase": "correct horse battery staple",
            })
            self.assertTrue(stored.ok)

            db_bytes = ctx.profile_storage_path("memory.db").read_bytes()
            self.assertNotIn(secret_text.encode("utf-8"), db_bytes)
            self.assertNotIn(b"correct horse battery staple", db_bytes)

            wrong = plugin.handle("document_vault", {"action": "retrieve", "doc_name": "Passport Scan", "passphrase": "wrongpass"})
            self.assertFalse(wrong.ok)

            right = plugin.handle("document_vault", {"action": "retrieve", "doc_name": "Passport Scan", "passphrase": "correct horse battery staple"})
            self.assertTrue(right.ok)
            self.assertEqual(right.data["content"], secret_text)


if __name__ == "__main__":
    unittest.main()
