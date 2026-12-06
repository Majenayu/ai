import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import assistant1


class ChatHistoryTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.history_path = os.path.join(self.temp_dir.name, "chat_history.json")
        self.history_file_patch = patch.object(
            assistant1, "chat_history_file", self.history_path
        )
        self.history_file_patch.start()

    def tearDown(self):
        self.history_file_patch.stop()
        self.temp_dir.cleanup()

    def test_chat_history_can_be_saved_and_loaded(self):
        history = [{"type": "processing", "user_command": "Hello"}]

        assistant1.save_chat_history(history)

        self.assertEqual(assistant1.load_chat_history(), history)

    def test_chat_request_uses_recent_history_and_falls_back_on_rate_limit(self):
        history = [
            {"type": "processing", "user_command": "My name is Alex"},
            {"type": "idle", "ai_response": "Nice to meet you, Alex."},
            {"type": "processing", "user_command": "What should I remember now?"},
        ]
        assistant1.save_chat_history(history)

        class FakeResponse:
            def __init__(self, status_code, answer=None):
                self.status_code = status_code
                self.text = "rate limited" if status_code == 429 else ""
                self.answer = answer

            def json(self):
                return {
                    "choices": [{"message": {"content": self.answer}}]
                }

        with (
            patch.object(assistant1, "API_KEY", "test-key"),
            patch.object(assistant1, "MODELS", ["primary-free", "fallback-free"]),
            patch.object(
                assistant1.requests,
                "post",
                side_effect=[
                    FakeResponse(429),
                    FakeResponse(200, "You told me your name is Alex."),
                ],
            ) as request,
        ):
            answer = assistant1.chat_with_ai("What should I remember now?")

        self.assertEqual(answer, "You told me your name is Alex.")
        self.assertEqual(request.call_count, 2)
        first_messages = request.call_args_list[0].kwargs["json"]["messages"]
        self.assertEqual(
            first_messages[1:],
            [
                {"role": "user", "content": "My name is Alex"},
                {"role": "assistant", "content": "Nice to meet you, Alex."},
                {"role": "user", "content": "What should I remember now?"},
            ],
        )
        self.assertEqual(
            request.call_args_list[1].kwargs["json"]["model"], "fallback-free"
        )


if __name__ == "__main__":
    unittest.main()
