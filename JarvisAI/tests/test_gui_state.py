import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from gui_state import event_message, reduce_status


class GuiStateTests(unittest.TestCase):
    def test_history_timestamp_is_preserved(self):
        message = event_message({
            "action": "thinking",
            "timestamp": "09:15:27",
            "user_command": "Good morning",
        })

        self.assertEqual(message["timestamp"], "09:15:27")

    def test_user_reply_and_fallback_events_have_distinct_message_styles(self):
        user = event_message({
            "action": "thinking",
            "timestamp": 1_700_000_000,
            "user_command": "Hello Sunday",
        })
        reply = event_message({
            "action": "speaking",
            "timestamp": 1_700_000_001,
            "ai_response": "Hello.",
        })
        warning = event_message({
            "action": "thinking",
            "timestamp": 1_700_000_002,
            "ai_response": "Sorry, I didn't get a reply. Please try again.",
        })

        self.assertEqual(user["role"], "user")
        self.assertEqual(reply["role"], "assistant")
        self.assertEqual(warning["role"], "warning")
        self.assertEqual(len(user["timestamp"]), 8)

    def test_backend_state_carries_provider_mic_and_confirmation_data(self):
        state = reduce_status({}, {
            "action": "thinking",
            "provider": "groq",
            "model": "fast-model",
            "response_ms": 1250,
            "mic_muted": False,
            "mic_level": 0.3,
            "confirmation": {"action": "restart", "expires_at": 2000},
        })

        self.assertEqual(state["label"], "Thinking")
        self.assertEqual(state["provider"], "groq")
        self.assertEqual(state["response_ms"], 1250)
        self.assertEqual(state["mic_level"], 0.3)
        self.assertEqual(state["confirmation"]["action"], "restart")

        state = reduce_status(state, {"action": "idle", "confirmation": None})
        self.assertIsNone(state["confirmation"])
        self.assertEqual(state["label"], "Ready")

    def test_error_state_is_explicit_and_mic_level_resets(self):
        state = reduce_status({}, {
            "action": "error",
            "error": "No microphone",
            "mic_level": None,
        })

        self.assertEqual(state["label"], "Error")
        self.assertEqual(state["error"], "No microphone")
        self.assertEqual(state["mic_level"], 0.0)


if __name__ == "__main__":
    unittest.main()
