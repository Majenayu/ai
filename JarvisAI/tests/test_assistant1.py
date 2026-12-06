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

    def test_empty_reasoning_only_replies_return_spoken_fallback(self):
        class FakeResponse:
            status_code = 200

            def json(self):
                return {
                    "choices": [{
                        "message": {
                            "content": "",
                            "reasoning": "Internal reasoning without a user-facing answer.",
                        }
                    }]
                }

        with (
            patch.object(assistant1, "API_KEY", "test-key"),
            patch.object(assistant1, "MODELS", ["free-model"]),
            patch.object(assistant1, "MODEL_RETRY_DELAY_SECONDS", 0),
            patch.object(assistant1.requests, "post", return_value=FakeResponse()) as request,
            patch.object(assistant1.time, "sleep"),
        ):
            answer = assistant1.chat_with_ai("Tell me something")

        self.assertEqual(answer, assistant1.AI_FALLBACK_RESPONSE)
        self.assertEqual(request.call_count, 2)
        self.assertEqual(request.call_args.kwargs["json"]["max_tokens"], 500)

    def test_request_timeout_returns_spoken_fallback(self):
        with (
            patch.object(assistant1, "API_KEY", "test-key"),
            patch.object(assistant1, "MODELS", ["free-model"]),
            patch.object(assistant1, "MODEL_RETRY_DELAY_SECONDS", 0),
            patch.object(
                assistant1.requests,
                "post",
                side_effect=assistant1.requests.exceptions.Timeout("slow"),
            ) as request,
            patch.object(assistant1.time, "sleep"),
        ):
            answer = assistant1.chat_with_ai("Tell me something")

        self.assertEqual(answer, assistant1.AI_FALLBACK_RESPONSE)
        self.assertEqual(request.call_count, 2)

    def test_turn_deadline_bounds_requests_and_stops_late_responses(self):
        clock = [100.0]

        class FakeResponse:
            status_code = 429
            text = "rate limited"

        def fake_post(*args, **kwargs):
            clock[0] += 6
            return FakeResponse()

        with (
            patch.object(assistant1.time, "monotonic", side_effect=lambda: clock[0]),
            patch.object(assistant1, "API_KEY", "test-key"),
            patch.object(assistant1, "MODELS", ["first-free", "second-free"]),
            patch.object(assistant1.requests, "post", side_effect=fake_post) as request,
        ):
            answer = assistant1.chat_with_ai("Tell me something", deadline=110.0)

        self.assertEqual(answer, assistant1.AI_FALLBACK_RESPONSE)
        self.assertEqual(request.call_count, 2)
        self.assertEqual(
            [call.kwargs["timeout"] for call in request.call_args_list],
            [5.0, 4.0],
        )
        self.assertGreaterEqual(clock[0], 110.0)

    def test_local_time_command_bypasses_model_classification(self):
        with (
            patch.object(
                assistant1,
                "classify_tool_intent",
                side_effect=AssertionError("classifier should not run"),
            ),
            patch.object(assistant1, "speak"),
        ):
            handled = assistant1.handle_system_command("What time is it?")

        self.assertTrue(handled)


if __name__ == "__main__":
    unittest.main()
