import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import assistant1
from providers import ProviderRouter
from sunday.plugins import PluginContext, PluginManager, PluginResult, SkillPlugin, skill


class FrameworkSection1Tests(unittest.TestCase):
    def test_skill_decorator_and_skill_plugin_dispatch(self):
        class DemoSkills:
            @skill(
                ability_id="0006",
                name="demo_ping",
                description="Ping demo skill",
                triggers=["ping demo"],
                parameters={
                    "type": "object",
                    "properties": {"label": {"type": "string"}},
                    "required": ["label"],
                    "additionalProperties": False,
                },
                permissions=["notifications"],
            )
            def demo_ping(params, ctx):
                return PluginResult(True, f"pong {params['label']}", f"pong {params['label']}")

        class DemoPlugin(SkillPlugin):
            skills_module = DemoSkills

        with tempfile.TemporaryDirectory() as tmp:
            ctx = PluginContext("demo", tmp, permissions={"notifications"})
            plugin = DemoPlugin()
            plugin.setup(ctx)
            res = plugin.handle("demo_ping", {"label": "ok"})
            self.assertTrue(res.ok)
            self.assertEqual(res.speech, "pong ok")

            no_perm_ctx = PluginContext("demo", tmp, permissions=set())
            plugin2 = DemoPlugin()
            plugin2.setup(no_perm_ctx)
            with self.assertRaises(PermissionError):
                plugin2.handle("demo_ping", {"label": "ok"})

    def test_profile_isolation_and_privacy_mute_context_hooks(self):
        state = {"profile": "default", "muted": False}
        with tempfile.TemporaryDirectory() as tmp:
            ctx = PluginContext(
                "privacy",
                tmp,
                permissions={"mic"},
                active_profile=lambda: state["profile"],
                set_active_profile=lambda p: state.__setitem__("profile", p),
                set_privacy_mute=lambda m: state.__setitem__("muted", bool(m)),
                is_privacy_muted=lambda: state["muted"],
            )
            p1 = ctx.profile_storage_path("notes.json")
            ctx.switch_active_profile("Alice Smith")
            p2 = ctx.profile_storage_path("notes.json")
            self.assertNotEqual(p1, p2)
            self.assertIn("alice_smith", str(p2))
            self.assertTrue(ctx.stop_listening())
            self.assertTrue(ctx.is_mic_muted())
            self.assertTrue(ctx.resume_listening())
            self.assertFalse(ctx.is_mic_muted())

    def test_ollama_optional_fallback_in_provider_router(self):
        router = ProviderRouter.from_env({
            "PROVIDER_ORDER": "openrouter",
            "OPENROUTER_API_KEY": "or-key",
            "OPENROUTER_MODELS": "or-model",
            "OLLAMA_HOST": "http://127.0.0.1:11434",
            "OLLAMA_MODEL": "llama3.2:3b",
        })
        candidates = [(p.name, m) for p, m in router.candidates()]
        self.assertEqual(candidates, [("openrouter", "or-model"), ("ollama", "llama3.2:3b")])

        fake_resp = Mock(status_code=200, headers={})
        with patch("sunday.ai.providers.requests.post", return_value=fake_resp) as post:
            ollama_provider, model = list(router.candidates())[1]
            router.request(ollama_provider, model, {"messages": []}, timeout=2)
        self.assertNotIn("Authorization", post.call_args.kwargs["headers"])
        self.assertEqual(post.call_args.args[0], "http://127.0.0.1:11434/v1/chat/completions")

    def test_classify_tool_intent_accepts_native_tool_calls(self):
        fake_resp = Mock(
            status_code=200,
            headers={},
            json=lambda: {
                "choices": [{
                    "message": {
                        "content": None,
                        "tool_calls": [{
                            "function": {
                                "name": "get_time",
                                "arguments": "{}",
                            }
                        }],
                    }
                }]
            },
        )
        router = ProviderRouter.from_env({
            "PROVIDER_ORDER": "openrouter",
            "OPENROUTER_API_KEY": "or-key",
            "OPENROUTER_MODELS": "or-model",
        })
        with (
            patch.object(assistant1, "provider_router", router),
            patch.object(assistant1.requests, "post", return_value=fake_resp),
        ):
            name, args = assistant1.classify_tool_intent("what time is it")
        self.assertEqual((name, args), ("get_time", {}))

    def test_all_section_1_plugins_load_cleanly_and_cover_1_to_100(self):
        manager = assistant1.plugin_manager
        self.assertEqual(manager.load_errors, {})
        catalog = manager.catalog(section="PERSONAL ASSISTANT & ORGANIZER")
        self.assertEqual(len(catalog["items"]), 100)
        self.assertTrue(all(item["status"] == "enabled" for item in catalog["items"]))
        manager.set_enabled("utilities", False)
        try:
            self.assertFalse(manager.registry.get("voice_calculator").enabled)
            self.assertTrue(manager.registry.get("manage_todo").enabled)
        finally:
            manager.set_enabled("utilities", True)


if __name__ == "__main__":
    unittest.main()
