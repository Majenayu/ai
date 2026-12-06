import sys
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import assistant1
from tools import ToolError, create_registry
from tools.registry import parse_intent


class ToolRegistryTests(unittest.TestCase):
    def test_registered_tools_require_valid_exact_arguments(self):
        registry = create_registry()
        self.assertIn("get_time", [tool["name"] for tool in registry.definitions()])
        with self.assertRaises(ToolError):
            registry.run("search_web", {"query": "weather", "url": "https://example.com"})
        with self.assertRaises(ToolError):
            registry.run("search_web", {"query": 12})

    def test_intent_parser_rejects_unregistered_tools_and_non_json(self):
        registry = create_registry()
        with self.assertRaises(ToolError):
            parse_intent('{"tool":"run_shell","arguments":{"command":"whoami"}}', registry)
        with self.assertRaises(ToolError):
            parse_intent("```json\n{\"tool\":null,\"arguments\":{}}\n```", registry)

    def test_intent_parser_accepts_only_registered_schema(self):
        registry = create_registry()
        self.assertEqual(
            parse_intent('{"tool":"search_web","arguments":{"query":"weather"}}', registry),
            ("search_web", {"query": "weather"}),
        )
        with self.assertRaises(ToolError):
            parse_intent('{"tool":"search_web","arguments":{"query":"weather","url":"bad"}}', registry)


class ConfirmationTests(unittest.TestCase):
    def tearDown(self):
        assistant1.pending_confirmation = None

    def test_sensitive_tool_needs_spoken_yes(self):
        with (
            patch.object(assistant1, "classify_tool_intent", return_value=("shutdown", {})),
            patch.object(assistant1, "speak") as speak,
            patch.object(assistant1.tool_registry, "run") as run,
        ):
            self.assertTrue(assistant1.handle_system_command("shut down", "voice"))
            speak.assert_called_once_with("Please say yes to confirm shutdown, or no to cancel.")
            run.assert_not_called()
            assistant1.handle_system_command("yes", "text")
            run.assert_not_called()
            assistant1.handle_system_command("yes", "voice")
            run.assert_called_once_with("shutdown", {})

    def test_sensitive_action_is_not_staged_from_text_mode(self):
        with (
            patch.object(assistant1, "classify_tool_intent", return_value=("restart", {})),
            patch.object(assistant1, "speak") as speak,
        ):
            assistant1.handle_system_command("restart", "text")
        self.assertIsNone(assistant1.pending_confirmation)
        speak.assert_called_once_with("For safety, request this action aloud in voice mode.")


if __name__ == "__main__":
    unittest.main()
