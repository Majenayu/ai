import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import assistant1
from providers import ProviderRouter


def build_router(groq=(), gemini=(), openrouter=(), order="groq,gemini,openrouter"):
    env = {
        "PROVIDER_ORDER": order,
        "GROQ_API_KEY": "groq-test" if groq else "",
        "GROQ_MODELS": ",".join(groq),
        "GEMINI_API_KEY": "gemini-test" if gemini else "",
        "GEMINI_MODELS": ",".join(gemini),
        "OPENROUTER_API_KEY": "openrouter-test" if openrouter else "",
        "OPENROUTER_MODELS": ",".join(openrouter),
    }
    return ProviderRouter.from_env(env)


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
                self.headers = {"Retry-After": "30"} if status_code == 429 else {}

            def json(self):
                return {
                    "choices": [{"message": {"content": self.answer}}]
                }

        with (
            patch.object(
                assistant1,
                "provider_router",
                build_router(groq=["fast"], openrouter=["backup"]),
            ),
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
            request.call_args_list[1].kwargs["json"]["model"], "backup"
        )
        self.assertIn("api.groq.com", request.call_args_list[0].args[0])
        self.assertIn(
            "openrouter.ai",
            request.call_args_list[1].args[0],
        )

    def test_empty_reasoning_only_replies_return_spoken_fallback(self):
        class FakeResponse:
            status_code = 200
            headers = {}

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
            patch.object(
                assistant1,
                "provider_router",
                build_router(groq=["fast"]),
            ),
            patch.object(assistant1.requests, "post", return_value=FakeResponse()) as request,
        ):
            answer = assistant1.chat_with_ai("Tell me something")

        self.assertEqual(answer, assistant1.AI_FALLBACK_RESPONSE)
        self.assertEqual(request.call_count, 1)
        self.assertEqual(request.call_args.kwargs["json"]["max_tokens"], 500)

    def test_request_timeout_returns_spoken_fallback(self):
        with (
            patch.object(
                assistant1,
                "provider_router",
                build_router(groq=["fast"], openrouter=["backup"]),
            ),
            patch.object(
                assistant1.requests,
                "post",
                side_effect=assistant1.requests.exceptions.Timeout("slow"),
            ) as request,
        ):
            answer = assistant1.chat_with_ai("Tell me something")

        self.assertEqual(answer, assistant1.AI_FALLBACK_RESPONSE)
        self.assertEqual(request.call_count, 2)

    def test_turn_deadline_bounds_requests_and_stops_late_responses(self):
        clock = [100.0]

        class FakeResponse:
            status_code = 429
            text = "rate limited"
            headers = {"Retry-After": "30"}

        def fake_post(*args, **kwargs):
            clock[0] += 6
            return FakeResponse()

        with (
            patch.object(assistant1.time, "monotonic", side_effect=lambda: clock[0]),
            patch.object(
                assistant1,
                "provider_router",
                build_router(groq=["first-free"], gemini=["second-free"]),
            ),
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


class GuiEventTests(unittest.TestCase):
    def test_activate_once_bypasses_missing_wake_word_model(self):
        commands = assistant1.queue.Queue()
        commands.put({"type": "activate_once"})
        assistant1.pending_gui_command = None

        with (
            patch.object(assistant1, "gui_command_queue", commands),
            patch.object(assistant1, "wakeword_model", None),
            patch.object(assistant1, "mic_muted", False),
            patch.object(assistant1, "shutdown_event", assistant1.threading.Event()),
            patch.object(assistant1, "timing_log"),
        ):
            activated = assistant1.listen_for_wake_word()

        self.assertTrue(activated)
        self.assertEqual(
            assistant1.pending_gui_command,
            {"source": "voice"},
        )
        assistant1.pending_gui_command = None

    def test_local_reply_reports_local_provider(self):
        with patch.object(assistant1, "notify_gui") as notify:
            answer = assistant1._publish_ai_reply("It is noon.", "local")

        self.assertEqual(answer, "It is noon.")
        self.assertEqual(notify.call_args.kwargs["provider"], "local")
        self.assertEqual(notify.call_args.kwargs["model"], "local")

    def test_status_updates_are_appended_without_overwriting_prior_events(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            event_path = os.path.join(temp_dir, "events.jsonl")
            status_path = os.path.join(temp_dir, "status.json")
            with patch.dict(
                os.environ,
                {
                    "SUNDAY_EVENT_FILE": event_path,
                    "SUNDAY_STATUS_FILE": status_path,
                },
            ):
                assistant1.notify_gui("thinking", user_command="First")
                assistant1.notify_gui("speaking", ai_response="Second")

            with open(event_path, encoding="utf-8") as event_file:
                events = [json.loads(line) for line in event_file]

        self.assertEqual(len(events), 2)
        self.assertEqual(events[0]["user_command"], "First")
        self.assertEqual(events[1]["ai_response"], "Second")
        self.assertNotEqual(events[0]["session_id"], "")

    def test_status_event_includes_resolved_microphone_name(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            event_path = os.path.join(temp_dir, "events.jsonl")
            with (
                patch.dict(os.environ, {"SUNDAY_EVENT_FILE": event_path}),
                patch.object(
                    assistant1,
                    "selected_microphone",
                    SimpleNamespace(name="Realtek Microphone Array"),
                ),
            ):
                assistant1.notify_gui("listening", mic_level=0.25)

            with open(event_path, encoding="utf-8") as event_file:
                event = json.loads(event_file.readline())

        self.assertEqual(event["mic_device"], "Realtek Microphone Array")

    def test_settings_can_clear_mic_override_and_reselect_automatically(self):
        with (
            patch.object(assistant1, "MIC_DEVICE_SETTING", "Realtek"),
            patch.object(assistant1, "selected_microphone", object()),
            patch.object(assistant1, "microphone_reconfigure_event") as reconfigure,
            patch.object(assistant1, "notify_gui"),
        ):
            assistant1._process_gui_control({
                "type": "settings",
                "settings": {"mic_device": None},
            })

            self.assertEqual(assistant1.MIC_DEVICE_SETTING, "")
            self.assertIsNone(assistant1.selected_microphone)
            reconfigure.set.assert_called_once_with()

    def test_missing_provider_key_stays_in_error_state(self):
        router = Mock()
        router.active_provider_names.return_value = []
        router.configured_provider_names.return_value = []
        thread = Mock()

        with (
            patch.object(assistant1.threading, "Thread", return_value=thread),
            patch.object(assistant1, "provider_router", router),
            patch.object(assistant1, "init_tts", return_value=True),
            patch.object(assistant1, "init_piper_tts"),
            patch.object(assistant1, "init_speech_recognition", return_value=True),
            patch.object(assistant1, "init_wake_word", return_value=True),
            patch.object(assistant1, "notify_gui") as notify,
            patch.object(assistant1, "speak") as speak,
        ):
            assistant1.main()

        self.assertEqual(notify.call_args.args[0], "error")
        self.assertIn("No AI provider key is configured", notify.call_args.kwargs["error"])
        speak.assert_not_called()

    def test_activate_once_listens_without_an_empty_command_prompt(self):
        router = Mock()
        router.active_provider_names.return_value = ["groq"]
        shutdown = assistant1.threading.Event()
        thread = Mock()

        def finish_after_command():
            shutdown.set()
            return "exit"

        with (
            patch.object(assistant1.threading, "Thread", return_value=thread),
            patch.object(assistant1, "current_mode", "speak"),
            patch.object(assistant1, "pending_gui_command", {"source": "voice"}),
            patch.object(assistant1, "pending_confirmation", None),
            patch.object(assistant1, "shutdown_event", shutdown),
            patch.object(assistant1, "mic_muted", False),
            patch.object(assistant1, "provider_router", router),
            patch.object(assistant1, "init_tts", return_value=True),
            patch.object(assistant1, "init_piper_tts"),
            patch.object(assistant1, "init_speech_recognition", return_value=True),
            patch.object(assistant1, "init_wake_word", return_value=True),
            patch.object(assistant1, "listen_for_wake_word", return_value=True),
            patch.object(assistant1, "listen_for_command", side_effect=finish_after_command),
            patch.object(assistant1, "notify_gui"),
            patch.object(assistant1, "interrupt_speech"),
            patch.object(assistant1, "speak") as speak,
        ):
            assistant1.main()

        self.assertEqual(speak.call_args_list[1].args[0], "Yes, how can I help you?")
        self.assertNotIn(
            "Sorry, I didn't catch that. Please try again.",
            [call.args[0] for call in speak.call_args_list],
        )


if __name__ == "__main__":
    unittest.main()
