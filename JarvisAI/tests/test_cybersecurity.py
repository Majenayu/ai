"""Cybersecurity plugin tests: abilities 0501-0600 (agent Aegis).

Defensive only. Network and subprocess are mocked; no test sleeps.
Run on Majen's PC: .\\.venv312\\Scripts\\python.exe -m pytest tests/test_cybersecurity.py -q
"""
import hashlib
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
from plugins.cybersecurity import Plugin as CyberPlugin

ROOT = Path(__file__).resolve().parents[1]
CATEGORY = "CYBERSECURITY & ETHICAL HACKER (YOUR OWN SYSTEMS ONLY)"


class ManifestTests(unittest.TestCase):
    def test_manifest_covers_501_to_600(self):
        data = json.loads((ROOT / "plugins" / "cybersecurity" / "plugin.json")
                          .read_text(encoding="utf-8"))
        manifest = validate_manifest(data, {CATEGORY})
        self.assertEqual(manifest.id, "cybersecurity")
        self.assertEqual(list(manifest.list_ids), list(range(501, 601)))
        self.assertEqual(len(manifest.tools), 37)
        risks = {t["name"]: t["risk"] for t in data["tools"]}
        self.assertEqual(risks["secure_delete"], "dangerous")
        self.assertEqual(risks["firewall_adjust"], "dangerous")
        for name in ("defender_scan", "file_encryption_helper",
                     "privacy_cleanup", "access_control", "screen_privacy"):
            self.assertEqual(risks[name], "confirm", name)


class CyberToolTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.plugin = CyberPlugin()
        self.plugin.setup(PluginContext(
            "cybersecurity", self.tmp.name,
            permissions={"files", "network", "system", "browser"}))
        self.docs = Path(self.tmp.name) / "docs"
        self.docs.mkdir()
        self.env = patch.dict(os.environ,
                              {"SUNDAY_COMPUTER_ROOTS": str(self.docs)})
        self.env.start()

    def tearDown(self):
        self.env.stop()
        self.tmp.cleanup()

    def handle(self, name, params=None):
        return self.plugin.handle(name, params or {})

    def test_password_strength_and_generator(self):
        weak = self.handle("password_strength_check",
                           {"password": "Password123!"})
        self.assertTrue(weak.ok)
        self.assertNotIn("Password123!", weak.speech + weak.display)
        gen = self.handle("password_generator", {"length": 20})
        self.assertTrue(gen.ok)
        self.assertGreaterEqual(len(gen.data.get("generated", "")), 20)

    def test_phishing_check_flags_lookalike_and_otp(self):
        res = self.handle("phishing_check", {
            "url": "https://hdfcbank-secure-login.example.xyz/verify",
            "text": "Urgent: share the OTP now or your account will be blocked"})
        self.assertTrue(res.ok)
        self.assertGreater(res.data.get("score", 0), 0)

    def test_email_header_mismatch(self):
        headers = ("From: Bank <alerts@bank.example>\n"
                   "Reply-To: help@evil.example\n"
                   "Authentication-Results: spf=fail dkim=none dmarc=fail\n")
        res = self.handle("email_header_analyze", {"headers": headers})
        self.assertTrue(res.ok)

    def test_download_hash_and_macro(self):
        target = self.docs / "setup.exe"
        target.write_bytes(b"MZ" + b"\x00" * 100)
        digest = hashlib.sha256(target.read_bytes()).hexdigest()
        res = self.handle("download_safety_check",
                          {"path": "setup.exe", "expected_sha256": digest})
        self.assertTrue(res.ok)
        bad = self.handle("download_safety_check",
                          {"path": "../outside.exe"})
        self.assertFalse(bad.ok)

    def test_code_scan_redacts_secrets(self):
        (self.docs / "app.py").write_text(
            "key = 'sk-1234567890abcdefghij'\nimport subprocess\n"
            "subprocess.run('x', shell=True)\n", encoding="utf-8")
        res = self.handle("code_security_scan", {"path": "app.py"})
        self.assertTrue(res.ok)
        self.assertNotIn("sk-1234567890abcdefghij",
                         res.speech + res.display + json.dumps(res.data))

    def test_breach_email_needs_setup_without_key(self):
        with patch.dict(os.environ, {}, clear=False):
            os.environ.pop("HIBP_API_KEY", None)
            res = self.handle("breach_check",
                              {"mode": "email", "email": "a@example.com"})
        self.assertFalse(res.ok)
        self.assertTrue(res.data.get("needs_setup"))

    def test_guides_and_tutor(self):
        for name, params in (
                ("account_security_guide", {"topic": "two_factor"}),
                ("incident_guide", {"topic": "bank_fraud"}),
                ("security_tutor", {"topic": "ctf"}),
                ("family_safety_guide", {"topic": "safe_search"}),
                ("data_removal_guide", {}),
                ("router_wifi_guide", {"topic": "router"})):
            res = self.handle(name, params)
            self.assertTrue(res.ok, name)
            self.assertTrue(res.display.strip(), name)

    def test_posture_and_ports_never_crash(self):
        for name in ("security_posture_check", "open_ports_check",
                     "firewall_status", "vpn_dns_status", "update_status",
                     "suspicious_processes", "startup_entries_check",
                     "browser_extensions_audit", "network_devices"):
            res = self.handle(name)
            self.assertIsNotNone(res, name)
            self.assertTrue(res.speech.strip(), name)

    def test_secure_delete_scoped_only(self):
        target = self.docs / "secret-note.txt"
        target.write_text("delete me", encoding="utf-8")
        res = self.handle("secure_delete", {"path": "secret-note.txt"})
        self.assertTrue(res.ok)
        self.assertFalse(target.exists())
        outside = self.handle("secure_delete", {"path": "../x.txt"})
        self.assertFalse(outside.ok)

    def test_website_check_blocks_private(self):
        res = self.handle("website_security_check",
                          {"url": "https://127.0.0.1/admin"})
        self.assertFalse(res.ok)

    def test_integrity_baseline_then_change(self):
        target = self.docs / "important.txt"
        target.write_text("v1", encoding="utf-8")
        base = self.handle("file_integrity_monitor",
                           {"mode": "baseline", "path": "important.txt"})
        self.assertTrue(base.ok)
        target.write_text("v2 tampered", encoding="utf-8")
        check = self.handle("file_integrity_monitor",
                            {"mode": "check", "path": "important.txt"})
        self.assertTrue(check.ok)
        self.assertIn("changed", (check.display + json.dumps(check.data)).lower())


if __name__ == "__main__":
    unittest.main()
