import shutil
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import assistant1
from hud_bridge import HudBridge
from sunday.plugins.base import PluginContext
from sunday.plugins.catalog import parse_catalog
from sunday.plugins.loader import PluginManager
from sunday.plugins.manifest import validate_manifest
from sunday.plugins.new import create_plugin
from sunday.plugins.registry import PluginRegistry, ToolError, ToolSpec, parse_intent
from sunday.plugins.scheduler import JobScheduler


ROOT = Path(__file__).resolve().parents[1]


class PluginManifestTests(unittest.TestCase):
    def test_manifest_rejects_tool_permission_not_declared_by_plugin(self):
        manifest = {
            "id": "test-power",
            "name": "Test",
            "version": "1.0",
            "description": "Test plugin",
            "author": "Tests",
            "category": "PERSONAL ASSISTANT & ORGANIZER",
            "list_ids": [1],
            "tools": [{
                "name": "run_test",
                "description": "Run a test",
                "parameters": {"type": "object", "properties": {}, "required": []},
                "risk": "safe",
                "permissions": ["system"],
            }],
            "permissions": [],
            "requires": {"pip": [], "env": [], "os": []},
            "settings": [],
            "examples": [],
        }

        with self.assertRaisesRegex(ValueError, "undeclared permission"):
            validate_manifest(manifest)

    def test_broken_plugin_is_reported_without_crashing_manager(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            shutil.copy(ROOT / "list.txt", root / "list.txt")
            broken = root / "plugins" / "broken"
            broken.mkdir(parents=True)
            (broken / "plugin.json").write_text("{ invalid json", encoding="utf-8")

            manager = PluginManager(root, start_scheduler=False)
            try:
                self.assertIn("broken", manager.load_errors)
                broken = manager.snapshot()["plugins"][0]
                self.assertEqual(broken["manifest"]["id"], "broken")
                self.assertEqual(broken["health"]["status"], "error")
            finally:
                manager.close()

    def test_catalog_has_exactly_one_thousand_unique_items(self):
        catalog = parse_catalog(ROOT / "list.txt")

        self.assertEqual(len(catalog), 1000)
        self.assertEqual(len({item.id for item in catalog}), 1000)
        self.assertEqual(catalog[0].id, 1)
        self.assertEqual(catalog[-1].id, 1000)

    def test_undeclared_context_permission_is_refused(self):
        context = PluginContext(
            "example", tempfile.mkdtemp(), permissions={"network"}
        )

        with self.assertRaises(PermissionError):
            context.require_permission("system")

    def test_risky_registry_tool_requires_confirmation_and_valid_schema(self):
        registry = PluginRegistry()
        registry.register(ToolSpec(
            name="change_system",
            description="Change a system setting.",
            parameters={
                "type": "object",
                "properties": {"value": {"type": "integer"}},
                "required": ["value"],
                "additionalProperties": False,
            },
            run=lambda **_kwargs: "changed",
            risk="dangerous",
            permissions=("system",),
        ))

        with self.assertRaisesRegex(ToolError, "spoken confirmation"):
            registry.run("change_system", {"value": 1})
        with self.assertRaisesRegex(ToolError, "must be an integer"):
            registry.run("change_system", {"value": "1"}, spoken_confirmation=True)
        self.assertEqual(
            parse_intent(
                '{"tool":"change_system","arguments":{"value":2}}', registry
            ),
            ("change_system", {"value": 2}),
        )
        self.assertEqual(
            registry.run("change_system", {"value": 1}, spoken_confirmation=True),
            "changed",
        )
        self.assertTrue(registry.activity[-1]["confirmation_used"])


class PluginSchedulerTests(unittest.TestCase):
    def test_jobs_survive_scheduler_recreation_and_can_be_cancelled(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "jobs.json"
            first = JobScheduler(path, lambda *_args: None, start_worker=False)
            job_id = first.schedule(
                "timer", "five-minutes", 9000, "say_hello", {"name": "Sunday"}
            )
            second = JobScheduler(path, lambda *_args: None, start_worker=False)

            self.assertEqual(second.list_jobs()[0]["id"], job_id)
            self.assertTrue(second.cancel("timer", "five-minutes"))
            self.assertEqual(second.list_jobs(), [])


class PluginTemplateIntegrationTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.root = Path(self.directory.name)
        shutil.copy(ROOT / "list.txt", self.root / "list.txt")
        (self.root / "plugins").mkdir()
        shutil.copytree(
            ROOT / "plugins" / "_template",
            self.root / "plugins" / "_template",
        )
        self.plugin_dir = create_plugin("greeting", [49], self.root)

    def tearDown(self):
        self.directory.cleanup()

    def test_create_reload_ui_catalog_call_and_disable_plugin(self):
        manager = PluginManager(
            self.root,
            plugin_dir=self.root / "plugins",
            start_scheduler=False,
        )
        bridge = HudBridge(
            self.root,
            plugin_dir=self.root / "plugins",
            start_at_end=False,
        )
        try:
            visible = bridge.get_powers()
            self.assertIn(
                "greeting",
                [item["manifest"]["id"] for item in visible["plugins"]],
            )
            catalog = bridge.get_catalog(query="49")
            self.assertTrue(any(
                item["id"] == "0049" and item["status"] == "enabled"
                for item in catalog["items"]
            ))

            old_manager = assistant1.plugin_manager
            old_registry = assistant1.tool_registry
            assistant1.plugin_manager = manager
            assistant1.tool_registry = manager.registry
            try:
                with patch.object(assistant1, "speak") as speak:
                    self.assertTrue(
                        assistant1.handle_system_command("say hello", "voice")
                    )
                speak.assert_called_once_with(
                    "Hello! The plugin system is working."
                )
                with patch.object(assistant1, "speak") as speak:
                    self.assertTrue(
                        assistant1.handle_system_command(
                            "disable greeting power", "voice"
                        )
                    )
                speak.assert_called_once_with("Greeting power disabled.")
            finally:
                assistant1.plugin_manager = old_manager
                assistant1.tool_registry = old_registry

            self.assertNotIn(
                "say_hello",
                {tool["name"] for tool in manager.registry.definitions()},
            )
            with self.assertRaisesRegex(ToolError, "disabled"):
                manager.registry.run("say_hello", {})
        finally:
            manager.close()
            bridge.close_powers()


if __name__ == "__main__":
    unittest.main()
