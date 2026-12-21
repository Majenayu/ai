"""Startup smoke: registry loads all plugins, audio libs absent, KeePassXC."""
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
ROOT = Path(__file__).resolve().parents[1]


class StartupSmokeTests(unittest.TestCase):
    def test_all_plugins_load_and_new_plugins_have_8_tools(self):
        from sunday.plugins.loader import PluginManager
        manager = PluginManager(ROOT, start_scheduler=False)
        self.assertIn("unified_memory", manager.plugins, manager.load_errors)
        self.assertIn("computer", manager.plugins, manager.load_errors)
        details = manager.registry.details()
        by_plugin = {}
        for tool in details:
            by_plugin.setdefault(tool["plugin_id"], []).append(tool)
            self.assertTrue(re.fullmatch(r"[a-z][a-z0-9_]*", tool["name"]), tool)
            self.assertIn(tool["risk"], {"safe", "confirm", "dangerous"}, tool)
            schema = tool["parameters"]
            self.assertEqual(schema.get("type"), "object", tool)
            self.assertIsInstance(schema.get("properties", {}), dict, tool)
        self.assertEqual(len(by_plugin["unified_memory"]), 8)
        self.assertEqual(len(by_plugin["computer"]), 8)

    def test_runtime_imports_without_audio_libs(self):
        code = (
            "import sys\n"
            "sys.modules['speech_recognition'] = None\n"
            "sys.modules['pyttsx3'] = None\n"
            "import sunday.core.runtime as runtime\n"
            "assert runtime.sr is None and runtime.pyttsx3 is None\n"
            "print('audio-absent import ok')\n"
        )
        completed = subprocess.run(
            [sys.executable, "-c", code], cwd=str(ROOT),
            capture_output=True, text=True, timeout=120)
        self.assertEqual(completed.returncode, 0, completed.stderr[-2000:])
        self.assertIn("audio-absent import ok", completed.stdout)

    def test_keepassxc_missing_is_clear_not_configured(self):
        from sunday.plugins import PluginContext
        from plugins.memory import Plugin as MemoryPlugin
        with tempfile.TemporaryDirectory() as tmp:
            plugin = MemoryPlugin()
            plugin.setup(PluginContext("memory", tmp,
                                       permissions={"system", "files"}))
            with patch("plugins.memory.skills._find_password_manager",
                       return_value=None):
                result = plugin.handle("open_password_manager",
                                       {"manager": "keepassxc"})
            self.assertFalse(result.ok)
            self.assertTrue(result.data.get("needs_setup"))
            self.assertIn("not configured", result.speech)


if __name__ == "__main__":
    unittest.main()
