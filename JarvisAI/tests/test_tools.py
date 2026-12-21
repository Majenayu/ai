import sys
import unittest
from pathlib import Path
from unittest.mock import ANY, Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import assistant1
from tools import ToolError, create_registry
from tools.registry import parse_intent


class ToolRegistryTests(unittest.TestCase):
    def test_registered_tools_require_valid_exact_arguments(self):
        registry = create_registry()
        names = [tool["name"] for tool in registry.definitions()]
        self.assertIn("get_time", names)
        self.assertIn("launch_app", names)
        self.assertNotIn("open_chrome", names)
        with self.assertRaises(ToolError):
            registry.run("search_web", {"query": "weather", "url": "https://example.com"})
        with self.assertRaises(ToolError):
            registry.run("search_web", {"query": 12})
        with self.assertRaises(ToolError):
            registry.run("launch_app", {"app": "notepad"})
        with self.assertRaises(ToolError):
            registry.run("control_volume", {"action": "set", "level": 101})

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

    def test_sensitive_tool_needs_hud_approval(self):
        with (
            patch.object(assistant1, "classify_tool_intent", return_value=("shutdown", {})),
            patch.object(assistant1, "speak") as speak,
            patch.object(assistant1.tool_registry, "run") as run,
        ):
            self.assertTrue(assistant1.handle_system_command("shut down", "voice"))
            speak.assert_called_once_with(
                "Please tap Approve in the HUD to shut down this computer, or say no to cancel."
            )
            run.assert_not_called()
            assistant1.handle_system_command("yes", "text")
            run.assert_not_called()
            assistant1.handle_system_command("yes", "voice")
            run.assert_not_called()  # dangerous: voice yes is not enough
            approval_id = assistant1.pending_confirmation[3]
            assistant1._process_gui_control(
                {"type": "approval_decision", "approval_id": approval_id,
                 "decision": "approve"})
            run.assert_called_once_with("shutdown", {}, approval_token=ANY)

    def test_expired_confirmation_cannot_execute(self):
        with (
            patch.object(assistant1, "classify_tool_intent", return_value=("shutdown", {})),
            patch.object(assistant1, "speak"),
            patch.object(assistant1.tool_registry, "run") as run,
            patch.object(assistant1.time, "monotonic", side_effect=[100.0, 131.0]),
        ):
            assistant1.handle_system_command("shut down", "voice")
            assistant1.handle_system_command("yes", "voice")

        run.assert_not_called()
        self.assertIsNone(assistant1.pending_confirmation)

    def test_sensitive_action_is_not_staged_from_text_mode(self):
        with (
            patch.object(assistant1, "classify_tool_intent", return_value=("restart", {})),
            patch.object(assistant1, "speak") as speak,
        ):
            assistant1.handle_system_command("restart", "text")
        self.assertIsNone(assistant1.pending_confirmation)
        speak.assert_called_once_with("For safety, request this action aloud in voice mode.")

    def test_closing_app_window_requires_spoken_confirmation(self):
        with (
            patch.object(
                assistant1, "classify_tool_intent",
                return_value=("close_window", {"app": "chrome"}),
            ),
            patch.object(assistant1, "speak") as speak,
            patch.object(assistant1.tool_registry, "run") as run,
        ):
            assistant1.handle_system_command("close Chrome", "voice")
            run.assert_not_called()
            speak.assert_called_once_with(
                "Please say yes to close the chrome window, or no to cancel."
            )
            assistant1.handle_system_command("yes", "voice")
            run.assert_called_once_with(
                "close_window", {"app": "chrome"}, approval_token=ANY
            )


class BuiltinCommandTests(unittest.TestCase):
    def setUp(self):
        assistant1.pending_confirmation = None
        assistant1.assistant_sleeping = False

    def test_clear_session_removes_history_and_notifies_both_guis(self):
        with (
            patch.object(assistant1, "save_chat_history") as save,
            patch.object(assistant1, "notify_gui") as notify,
            patch.object(assistant1, "speak") as speak,
        ):
            self.assertTrue(
                assistant1.handle_system_command("forget this chat", "text")
            )

        save.assert_called_once_with([])
        notify.assert_called_once_with("clear_history", confirmation=None)
        speak.assert_called_once()

    def test_voice_settings_commands_change_and_persist(self):
        engine = Mock()
        with (
            patch.object(assistant1, "VOICE_SPEED", 160),
            patch.object(assistant1, "tts_engine", engine),
            patch.object(assistant1, "_save_voice_settings") as save,
            patch.object(assistant1, "speak"),
        ):
            self.assertTrue(assistant1.handle_system_command("talk faster"))
            self.assertEqual(assistant1.VOICE_SPEED, 180)

        engine.setProperty.assert_called_once_with("rate", 180)
        save.assert_called_once_with(voice_speed=180)

    def test_stop_and_sleep_are_handled_without_provider_calls(self):
        with (
            patch.object(assistant1, "interrupt_speech") as interrupt,
            patch.object(assistant1, "classify_tool_intent") as classify,
            patch.object(assistant1, "speak"),
        ):
            self.assertTrue(assistant1.handle_system_command("stop"))
            self.assertTrue(assistant1.handle_system_command("go to sleep"))

        interrupt.assert_called_once_with()
        classify.assert_not_called()
        self.assertTrue(assistant1.assistant_sleeping)


if __name__ == "__main__":
    unittest.main()
