import json
import shutil
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from sunday.agents import load_agents, validate_agent
from sunday.core import runtime
from sunday.plugins.loader import PluginManager
from sunday.plugins.new import create_plugin
from sunday.plugins.registry import ToolError
from sunday.voice.manager import AgentVoiceManager
from sunday.plugins.manifest import PluginManifest


ROOT = Path(__file__).resolve().parents[1]


class AgentManifestTests(unittest.TestCase):
    def test_builtin_agent_manifests_validate_and_load(self):
        agents, errors = load_agents(ROOT / "agents")

        self.assertEqual(len(agents), 12)
        self.assertEqual(errors, {})
        self.assertEqual(agents["echo"]["color"], "#b388ff")
        self.assertEqual(agents["atlas"]["list_ids"], [236, 919, 920, 921, 922, 923, 924, 925, 926, 927])

    def test_manifest_rejects_invalid_color_and_wrong_directory_id(self):
        source = json.loads(
            (ROOT / "agents" / "echo" / "agent.json").read_text(encoding="utf-8")
        )
        source["color"] = "purple"
        with self.assertRaisesRegex(ValueError, "hex color"):
            validate_agent(source)
        with self.assertRaisesRegex(ValueError, "does not match directory"):
            validate_agent(source | {"color": "#b388ff"}, "other")

    def test_panel_manifest_validation_and_plugin_loader_panels(self):
        source = json.loads(
            (ROOT / "plugins" / "mail" / "plugin.json").read_text(encoding="utf-8")
        )
        manifest = PluginManifest.from_mapping(source)
        self.assertTrue(manifest.panels)
        self.assertIn("draft", {panel["id"] for panel in manifest.panels})
        source["panels"][0]["type"] = "unknown"
        with self.assertRaisesRegex(ValueError, "[Pp]anel.*type"):
            PluginManifest.from_mapping(source)

    def test_agent_profiles_have_distinct_piper_voice_ids(self):
        agents, errors = load_agents(ROOT / "agents")
        self.assertFalse(errors)
        ids = [profile["voice"]["id"] for profile in agents.values()]
        self.assertEqual(len(ids), len(set(ids)))
        self.assertTrue(all(profile["voice"]["provider"] == "piper" for profile in agents.values()))


class AgentPluginIntegrationTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        shutil.copy(ROOT / "list.txt", self.root / "list.txt")
        shutil.copytree(ROOT / "agents", self.root / "agents")
        (self.root / "plugins").mkdir()
        shutil.copytree(
            ROOT / "plugins" / "_template",
            self.root / "plugins" / "_template",
        )
        self.plugin_dir = create_plugin("greeting", [49], self.root)
        self.manager = PluginManager(
            self.root,
            plugin_dir=self.root / "plugins",
            start_scheduler=False,
        )

    def tearDown(self):
        self.manager.close()
        self.temp.cleanup()

    def test_plugin_tool_assignment_and_agent_toggle_update_registry_in_place(self):
        entry = self.manager.plugins["greeting"]
        original_instance = entry["instance"]
        tool = self.manager.registry.get("say_hello")
        self.assertEqual(tool.agent_id, "chrono")
        self.assertTrue(tool.enabled)

        self.manager.set_agent_enabled("chrono", False)

        self.assertFalse(self.manager.registry.get("say_hello").enabled)
        self.assertIs(self.manager.plugins["greeting"]["instance"], original_instance)
        self.assertFalse(self.manager.catalog(query="49")["items"][0]["status"] == "enabled")

        self.manager.set_agent_enabled("chrono", True)
        self.assertTrue(self.manager.registry.get("say_hello").enabled)

    def test_disabled_agent_tools_cannot_execute(self):
        handler = Mock(return_value="Hello!")
        self.manager.plugins["greeting"]["instance"].handle = handler
        self.manager.set_agent_enabled("chrono", False)

        with self.assertRaisesRegex(ToolError, "disabled"):
            self.manager.registry.run("say_hello", {})
        handler.assert_not_called()

    def test_plugin_enable_switch_changes_only_its_tool_state(self):
        original_instance = self.manager.plugins["greeting"]["instance"]
        self.manager.set_enabled("greeting", False)

        self.assertFalse(self.manager.registry.get("say_hello").enabled)
        self.assertIs(self.manager.plugins["greeting"]["instance"], original_instance)
        self.manager.set_enabled("greeting", True)
        self.assertTrue(self.manager.registry.get("say_hello").enabled)

    def test_agent_voice_and_model_preferences_are_validated_and_saved(self):
        settings = self.manager.set_agent_settings(
            "echo",
            {
                "voice_provider": "sapi",
                "voice_id": "voice-1",
                "voice_speed": 185,
                "model_preference": ["groq/model-a"],
            },
        )

        self.assertEqual(settings["voice_id"], "voice-1")
        self.assertEqual(settings["model_preference"], ["groq/model-a"])
        with self.assertRaisesRegex(ValueError, "provider/model"):
            self.manager.set_agent_settings(
                "echo", {"model_preference": ["not-a-model"]}
            )

    def test_catalog_agent_ownership_includes_map_override(self):
        rows = self.manager.catalog(query="0049")["items"]
        self.assertEqual(rows[0]["agent_id"], "chrono")


class AgentRoutingTests(unittest.TestCase):
    def test_explicit_address_and_automatic_tool_match_choose_agents(self):
        self.assertEqual(
            runtime._parse_agent_address("Echo, read my mail"),
            ("echo", "read my mail"),
        )
        self.assertEqual(
            runtime._parse_agent_address("Ask Scout who won the match"),
            ("scout", "who won the match"),
        )
        time_intent = runtime.local_tool_intent("what time is it")
        search_intent = runtime.local_tool_intent("search the web for weather")
        self.assertEqual(runtime.tool_registry.get(time_intent[0]).agent_id, "chrono")
        self.assertEqual(runtime.tool_registry.get(search_intent[0]).agent_id, "scout")

    def test_sticky_switch_phrase_forms_and_disabled_agent(self):
        echo, request = runtime._parse_agent_switch("Echo")
        self.assertEqual((echo, request), ("echo", ""))
        echo, request = runtime._parse_agent_switch("switch to Echo")
        self.assertEqual((echo, request), ("echo", ""))
        echo, request = runtime._parse_agent_switch("Echo, read my mail")
        self.assertEqual((echo, request), ("echo", "read my mail"))
        sunday, request = runtime._parse_agent_switch("back to Sunday")
        self.assertEqual((sunday, request), ("sunday", ""))

    def test_voice_manager_resolves_and_caches_each_voice_separately(self):
        with tempfile.TemporaryDirectory() as temp:
            manager = AgentVoiceManager(temp)
            echo = manager.resolve("echo", {"voice": {"provider": "piper", "id": "echo-voice", "speed": 170}})
            scout = manager.resolve("scout", {"voice": {"provider": "piper", "id": "scout-voice", "speed": 190}})
            self.assertNotEqual(echo["id"], scout["id"])
            self.assertEqual(echo["speed"], 170)
            self.assertIsNone(manager.load_piper("missing"))

    def test_specialist_prompt_contains_only_its_enabled_tools(self):
        tools = [
            {
                "enabled": True, "agent_id": "echo", "category": "Mail",
                "name": "list_emails", "description": "List email.",
            },
            {
                "enabled": True, "agent_id": "chrono", "category": "Time",
                "name": "get_time", "description": "Get time.",
            },
        ]
        with patch.object(runtime.tool_registry, "details", return_value=tools):
            prompt = runtime.build_system_prompt(agent_id="echo")

        self.assertIn("You are Echo", prompt)
        self.assertIn("list_emails", prompt)
        self.assertNotIn("get_time", prompt)
        self.assertNotIn("search_web", prompt)

    def test_agent_voice_is_selected_for_speech(self):
        engine = Mock()
        fake_manager = Mock()
        fake_manager.config.settings.agent_settings = {
            "echo": {
                "voice_provider": "sapi",
                "voice_id": "echo-voice",
                "voice_speed": 185,
            }
        }
        fake_manager.agents = {"echo": {"voice": {"provider": "sapi", "id": "", "speed": 160}}}
        with (
            patch.object(runtime, "plugin_manager", fake_manager),
            patch.object(runtime, "active_agent_id", "echo"),
            patch.object(runtime, "tts_engine", engine),
            patch.object(runtime, "speak_piper", return_value=False),
            patch.object(runtime, "speak_pyttsx3", return_value=True),
            patch.object(runtime, "is_listening", False),
        ):
            self.assertTrue(runtime.speak("A voice test."))

        engine.setProperty.assert_any_call("voice", "echo-voice")
        engine.setProperty.assert_any_call("rate", 185)


if __name__ == "__main__":
    unittest.main()
