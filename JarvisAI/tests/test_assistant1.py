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

    def test_capital_of_india_goes_to_the_provider_not_a_canned_reply(self):
        """Removing the hard-coded fallback means a real provider is consulted."""
        class FakeResponse:
            status_code = 200
            headers = {}

            def json(self):
                return {"choices": [{"message": {"content": "New Delhi."}}]}

        with (
            patch.object(assistant1, "provider_router", build_router(groq=["fast"])),
            patch.object(
                assistant1.requests, "post", return_value=FakeResponse()
            ) as request,
        ):
            answer = assistant1.chat_with_ai("what is the capital of India")

        self.assertEqual(answer, "New Delhi.")
        request.assert_called_once()
        self.assertIn("api.groq.com", request.call_args.args[0])

    def test_long_list_requests_get_full_reply_and_capability_aware_prompt(self):
        long_answer = "\n".join(f"{number}. Example item {number}." for number in range(1, 21))

        class FakeResponse:
            status_code = 200
            headers = {}

            def json(self):
                return {"choices": [{"message": {"content": long_answer}}]}

        with (
            patch.object(assistant1, "provider_router", build_router(groq=["fast"])),
            patch.object(
                assistant1.requests, "post", return_value=FakeResponse()
            ) as request,
        ):
            answer = assistant1.chat_with_ai("Give me 20 things I can do.")

        self.assertEqual(answer, long_answer)
        payload = request.call_args.kwargs["json"]
        self.assertEqual(payload["max_tokens"], 1200)
        system_prompt = payload["messages"][0]["content"]
        self.assertIn("speak aloud", system_prompt)
        self.assertIn("search_web", system_prompt)
        self.assertNotIn("list_emails", system_prompt)
        self.assertIn("requested full answer", system_prompt)

    def test_default_reply_prompt_stays_concise_but_knows_current_powers(self):
        prompt = assistant1.build_system_prompt()

        self.assertIn("usually one to three sentences", prompt)
        self.assertIn("get_time", prompt)
        # The prompt must list exactly the enabled tools; which ones are enabled
        # depends on the OS (Windows-only app tools are off on Linux CI).
        enabled = {tool["name"] for tool in assistant1.tool_registry.definitions()}
        for name in enabled:
            self.assertIn(name, prompt)
        if "take_screenshot" not in enabled:
            self.assertNotIn("take_screenshot", prompt)
        self.assertNotIn("I'm a text-only assistant", prompt)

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

    def test_voice_recognition_defers_user_event_to_single_turn_handler(self):
        source = SimpleNamespace(stream=object(), SAMPLE_WIDTH=2)
        microphone = Mock()
        microphone.__enter__ = Mock(return_value=source)
        microphone.__exit__ = Mock(return_value=False)
        recognizer = Mock()
        recognizer.listen.return_value = object()

        with (
            patch.object(
                assistant1, "get_microphone_device",
                return_value=SimpleNamespace(pyaudio_index=1, sample_rate=44100),
            ),
            patch.object(assistant1.sr, "Microphone", return_value=microphone),
            patch.object(assistant1, "recognizer", recognizer),
            patch.object(
                assistant1, "recognize_command_audio", return_value="hello Sunday"
            ),
            patch.object(assistant1, "start_turn"),
            patch.object(assistant1, "timing_log"),
            patch.object(assistant1, "play_ack_chime"),
            patch.object(assistant1, "notify_gui") as notify,
        ):
            result = assistant1.listen_for_command()

        self.assertEqual(result, "hello Sunday")
        self.assertFalse(any(
            call.kwargs.get("user_command") for call in notify.call_args_list
        ))

    def test_typed_turn_emits_user_message_once_and_keeps_full_display_reply(self):
        with (
            patch.object(assistant1, "load_chat_history", return_value=[]),
            patch.object(assistant1, "save_chat_history"),
            patch.object(assistant1, "start_turn"),
            patch.object(assistant1, "handle_system_command", return_value=False),
            patch.object(assistant1, "chat_with_ai", return_value="I don't know: 20–25."),
            patch.object(assistant1, "speak") as speak,
            patch.object(assistant1, "notify_gui") as notify,
        ):
            assistant1._process_user_command("Tell me a list", "text")

        user_events = [
            call for call in notify.call_args_list
            if call.kwargs.get("user_command") == "Tell me a list"
        ]
        self.assertEqual(len(user_events), 1)
        speak.assert_called_once_with(
            "I don't know: 20–25. The full answer is on screen.",
            display_text="I don't know: 20–25.",
        )

    def test_tts_event_displays_original_text_not_cleaned_tts_text(self):
        events = []

        def fake_tts(text):
            assistant1._begin_speaking(text)
            return True

        with (
            patch.object(assistant1, "notify_gui", side_effect=lambda *a, **k: events.append((a, k))),
            patch.object(assistant1, "speak_piper", side_effect=fake_tts),
            patch.object(assistant1, "speak_pyttsx3"),
            patch.object(assistant1, "speak_powershell"),
            patch.object(assistant1, "speak_windows_sapi"),
            patch.object(assistant1, "is_listening", False),
        ):
            self.assertTrue(
                assistant1.speak(
                    "I don't know: 20-25.",
                    display_text="I don't know: 20–25.",
                )
            )

        speech_event = next(kwargs for args, kwargs in events if args[0] == "speaking")
        self.assertEqual(speech_event["ai_response"], "I don't know: 20–25.")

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

    def test_clamp_wake_word_threshold_clamps_and_warns(self):
        from sunday.config import clamp_wake_word_threshold

        value, clamped, warning = clamp_wake_word_threshold(0.99)
        self.assertEqual(value, 0.8)
        self.assertTrue(clamped)
        self.assertIn("0.80", warning)

        value_low, clamped_low, warning_low = clamp_wake_word_threshold(0.01)
        self.assertEqual(value_low, 0.1)
        self.assertTrue(clamped_low)
        self.assertIn("0.10", warning_low)

        value_ok, clamped_ok, warning_ok = clamp_wake_word_threshold(0.6)
        self.assertEqual(value_ok, 0.6)
        self.assertFalse(clamped_ok)
        self.assertIsNone(warning_ok)

    def test_startup_self_test_reports_failures(self):
        with (
            patch.object(assistant1, "selected_microphone", None),
            patch.object(assistant1, "microphone_error", "No mic found"),
            patch.object(assistant1, "wakeword_model_name", None),
            patch.object(assistant1, "piper_voice", None),
            patch.object(assistant1, "tts_engine", None),
        ):
            report = assistant1.run_startup_self_test(
                mic_ok=False, wake_ok=False, tts_ok=False, stt_ok=False,
            )

        self.assertFalse(report["ok"])
        self.assertEqual(len(report["failed"]), 4)
        self.assertIn("mic: No mic found", report["message"])
        self.assertIn("wake model", report["message"])

    def test_unchanged_mic_setting_does_not_reconfigure_mic(self):
        sentinel = object()
        with (
            patch.object(assistant1, "MIC_DEVICE_SETTING", "Realtek"),
            patch.object(assistant1, "selected_microphone", sentinel),
            patch.object(assistant1, "microphone_reconfigure_event") as reconfigure,
            patch.object(assistant1, "notify_gui"),
        ):
            assistant1._process_gui_control({
                "type": "settings",
                "settings": {"mic_device": "Realtek", "wake_word_threshold": 0.6},
            })

            self.assertIs(assistant1.selected_microphone, sentinel)
            reconfigure.set.assert_not_called()

    def test_activate_once_during_conversation_listens_for_voice(self):
        router = Mock()
        router.active_provider_names.return_value = ["groq"]
        shutdown = assistant1.threading.Event()
        thread = Mock()
        commands = assistant1.queue.Queue()
        commands.put({"type": "activate_once"})
        captured = []

        def fake_listen():
            captured.append("listened")
            if len(captured) == 1:
                return "hello"
            shutdown.set()
            return "exit"

        with (
            patch.object(assistant1.threading, "Thread", return_value=thread),
            patch.object(assistant1, "current_mode", "speak"),
            patch.object(assistant1, "gui_command_queue", commands),
            patch.object(assistant1, "pending_gui_command", {"source": "voice"}),
            patch.object(assistant1, "pending_confirmation", None),
            patch.object(assistant1, "shutdown_event", shutdown),
            patch.object(assistant1, "mic_muted", False),
            patch.object(assistant1, "provider_router", router),
            patch.object(assistant1, "init_tts", return_value=True),
            patch.object(assistant1, "init_piper_tts", return_value=True),
            patch.object(assistant1, "init_speech_recognition", return_value=True),
            patch.object(assistant1, "init_wake_word", return_value=True),
            patch.object(assistant1, "listen_for_wake_word", return_value=True),
            patch.object(assistant1, "listen_for_command", side_effect=fake_listen),
            patch.object(assistant1, "_process_user_command"),
            patch.object(assistant1, "play_ack_chime"),
            patch.object(assistant1, "notify_gui"),
            patch.object(assistant1, "interrupt_speech"),
            patch.object(assistant1, "speak"),
        ):
            assistant1.main()

        self.assertEqual(len(captured), 2)

    def test_no_fake_action_answers_without_tool(self):
        fake_claims = [
            "Done! I've added buy milk to your to-do list.",
            "I set a reminder for 5 minutes from now.",
            "Your event has been created on your calendar.",
        ]
        for claim in fake_claims:
            class FakeResponse:
                status_code = 200
                headers = {}

                def json(self):
                    return {"choices": [{"message": {"content": claim}}]}

            with (
                patch.object(assistant1, "provider_router", build_router(groq=["fast"])),
                patch.object(assistant1.requests, "post", return_value=FakeResponse()),
            ):
                answer = assistant1.chat_with_ai("Add buy milk to my to-do list")

            self.assertNotIn("done", answer.lower())
            self.assertNotIn("i've added", answer.lower())
            self.assertNotIn("i set", answer.lower())
            self.assertNotIn("has been created", answer.lower())
            self.assertIn("couldn't complete", answer.lower())

    def test_sunday_runs_any_enabled_power_directly_without_handoff(self):
        with (
            patch.object(assistant1, "active_agent_id", "sunday"),
            patch.object(assistant1, "speak") as speak,
            patch.object(assistant1.tool_registry, "run", return_value="It's 10:00 AM.") as run,
        ):
            handled = assistant1.handle_system_command("What time is it?", agent_id="sunday")

        self.assertTrue(handled)
        run.assert_called_once_with("get_time", {})
        speak.assert_called_once_with("It's 10:00 AM.", agent_id="chrono")

    def test_local_parser_handles_parameterized_phrases(self):
        cases = [
            ("Remind me in 5 minutes to call mom", "set_time_reminder"),
            ("Add buy milk to my shopping list", "manage_shopping_list"),
            ("Calculate 18 percent of 250", "voice_calculator"),
            ("Convert 100 USD to EUR", "currency_converter"),
            ("Flip a coin", "random_picker"),
            ("Remind me daily at 09:00 to review schedule", "set_recurring_reminder"),
        ]
        for phrase, expected_tool in cases:
            intent = assistant1.local_tool_intent(phrase)
            self.assertIsNotNone(intent, msg=f"Failed to parse locally: {phrase}")
            self.assertEqual(intent[0], expected_tool)

    def test_classifier_makes_at_most_one_call_per_turn_and_sees_all_tools(self):
        class FakeResponse:
            status_code = 200
            headers = {}

            def json(self):
                return {"choices": [{"message": {"content": '{"tool":null,"arguments":{}}'}}]}

        router = build_router(groq=["m1", "m2"], openrouter=["or1"])
        with (
            patch.object(assistant1, "provider_router", router),
            patch.object(assistant1.requests, "post", return_value=FakeResponse()) as post,
        ):
            intent = assistant1.classify_tool_intent("something ambiguous", agent_id="sunday")

        self.assertEqual(intent, (None, {}))
        self.assertEqual(post.call_count, 1)
        system_msg = post.call_args.kwargs["json"]["messages"][0]["content"]
        self.assertIn("get_time", system_msg)
        self.assertIn("manage_todo", system_msg)

    def test_unicode_curly_apostrophe_fake_action_claims_are_blocked(self):
        fake_claims = [
            "Sure, I\u2019ll set a quick reminder for you to stretch in 10\u202fseconds.\n\nI\u2019ve scheduled the reminder now.",
            "Sure thing! I\u2019ve started a 10\u2011second timer named stretch.",
        ]
        for claim in fake_claims:
            cleaned = assistant1._enforce_no_fake_action_reply("remind me", claim, tool_succeeded=False)
            self.assertIn("couldn't complete", cleaned.lower())

    def test_natural_reminder_and_stopwatch_phrasings_route_locally(self):
        cases = [
            ("in 10 second to stretch", "set_time_reminder", {"message": "stretch", "in_seconds": 10}),
            ("remind me next 10 seconds to stretch", "set_time_reminder", {"message": "stretch", "in_seconds": 10}),
            ("remidn me in 5 min to drink tea", "set_time_reminder", {"message": "drink tea", "in_minutes": 5}),
            ("Start stopwatch", "stopwatch_action", {"action": "start"}),
            ("stopwatch lap", "stopwatch_action", {"action": "lap"}),
            ("stop stopwatch", "stopwatch_action", {"action": "stop"}),
            ("check stopwatch", "stopwatch_action", {"action": "status"}),
        ]
        for phrase, expected_tool, expected_args in cases:
            intent = assistant1.local_tool_intent(phrase)
            self.assertIsNotNone(intent, msg=f"Failed to parse: {phrase}")
            self.assertEqual(intent[0], expected_tool)
            for k, v in expected_args.items():
                self.assertEqual(intent[1].get(k), v, msg=f"Phrase {phrase!r} mismatch on {k}")

    def test_background_alert_queues_while_listening_and_notify_handles_title(self):
        while not assistant1.pending_spoken_alerts.empty():
            assistant1.pending_spoken_alerts.get_nowait()
        assistant1.pending_alert_event.clear()

        with (
            patch.object(assistant1, "is_listening", True),
            patch.object(assistant1, "speak") as speak_mock,
            patch.object(assistant1, "notify_gui") as notify_mock,
        ):
            assistant1.speak_alert("Timer finished: stretch")
            assistant1._handle_plugin_ui_notify(
                "notification",
                {"title": "Reminder", "message": "Time: stretch", "id": "abc"},
            )
            speak_mock.assert_not_called()
            self.assertTrue(assistant1.pending_alert_event.is_set())
            notify_mock.assert_called_once()
            self.assertEqual(notify_mock.call_args.args[0], "notification")

        with (
            patch.object(assistant1, "is_listening", False),
            patch.object(assistant1, "speak") as speak_mock,
        ):
            flushed = assistant1._flush_pending_alerts()
            self.assertTrue(flushed)
            speak_mock.assert_called_once_with("Timer finished: stretch", agent_id=None)
            self.assertFalse(assistant1.pending_alert_event.is_set())

    def test_missed_reminder_fires_once_after_plugin_manager_restart(self):
        from datetime import datetime
        import shutil
        import time
        from sunday.plugins.loader import PluginManager

        spoken = []
        notified = []
        root = Path(assistant1.RUNTIME_DIR)
        with tempfile.TemporaryDirectory() as tmpdir:
            tmp = Path(tmpdir)
            shutil.copytree(root / "agents", tmp / "agents")
            shutil.copy2(root / "list.txt", tmp / "list.txt")
            pdir = root / "plugins"
            with patch.dict(os.environ, {"SUNDAY_DISABLE_TOASTS": "1"}):
                m1 = PluginManager(
                    tmp,
                    plugin_dir=pdir,
                    context_options={"speak": spoken.append, "notify": lambda e, p: notified.append((e, p))},
                )
                past_iso = datetime.fromtimestamp(time.time() - 5).strftime("%Y-%m-%dT%H:%M:%S")
                m1.registry.run("set_time_reminder", {"message": "missed catchup", "at_iso": past_iso})
                m1.close()

                m2 = PluginManager(
                    tmp,
                    plugin_dir=pdir,
                    context_options={"speak": spoken.append, "notify": lambda e, p: notified.append((e, p))},
                )
                time.sleep(0.3)
                m2.close()

        self.assertEqual(spoken.count("Time: missed catchup"), 1)
        self.assertEqual(len(notified), 1)


class RoutingOrderTests(unittest.TestCase):
    """Table-driven regression tests for QA 0022.

    Specific plugin rules (notes, calendar, tasks, ...) must win over the
    generic web-search fallback, and a phrase that names a local data source
    (my notes / tasks / calendar / contacts / emails) must never be sent to
    web search.
    """

    def test_notes_phrases_route_to_search_notes_not_web_search(self):
        cases = [
            ("Search my personal notes for Project Alpha", "Project Alpha"),
            ("search notes about Project Alpha", "Project Alpha"),
            ("search my notes for meeting notes", "meeting notes"),
            ("search notes about vacation", "vacation"),
        ]
        for phrase, expected_query in cases:
            with self.subTest(phrase=phrase):
                intent = assistant1.local_tool_intent(phrase)
                self.assertEqual(
                    intent[0], "search_notes", msg=f"{phrase!r} -> {intent}"
                )
                self.assertEqual(
                    intent[1].get("query"),
                    expected_query,
                    msg=f"{phrase!r} query -> {intent}",
                )

    def test_search_my_notes_without_query_returns_search_notes(self):
        for phrase in ("search my notes", "search my personal notes"):
            with self.subTest(phrase=phrase):
                intent = assistant1.local_tool_intent(phrase)
                self.assertEqual(
                    intent[0], "search_notes", msg=f"{phrase!r} -> {intent}"
                )

    def test_other_local_data_phrases_never_become_web_search(self):
        cases = [
            "search my tasks for groceries",
            "search my calendar for tomorrow",
            "search my contacts for John",
            "search my emails for invoice",
            "find my note about Project Alpha",
        ]
        for phrase in cases:
            with self.subTest(phrase=phrase):
                intent = assistant1.local_tool_intent(phrase)
                tool = intent[0] if intent else None
                self.assertNotEqual(
                    tool,
                    "search_web",
                    msg=f"local data must not become web search: {phrase!r} -> {intent}",
                )

    def test_genuine_web_search_still_routes_to_search_web(self):
        cases = [
            ("search the web for weather", "weather"),
            ("google weather", "weather"),
            ("search for the capital of France", "the capital of france"),
            ("google best laptop 2026", "best laptop 2026"),
        ]
        for phrase, expected_query in cases:
            with self.subTest(phrase=phrase):
                intent = assistant1.local_tool_intent(phrase)
                self.assertEqual(
                    intent[0],
                    "search_web",
                    msg=f"web search should route: {phrase!r} -> {intent}",
                )
                self.assertEqual(
                    intent[1].get("query"),
                    expected_query,
                    msg=f"{phrase!r} query mismatch: {intent}",
                )

    def test_everyday_commands_still_route_locally(self):
        cases = [
            ("what time is it", "get_time", {}),
            ("date today", "get_date", {}),
            ("open chrome", "launch_app", {"app": "chrome"}),
            ("close chrome window", "close_window", {"app": "chrome"}),
            ("set volume to 50", "control_volume", {"action": "set", "level": 50}),
            ("mute volume", "control_volume", {"action": "mute"}),
            ("take a screenshot", "take_screenshot", {}),
            ("shut down the computer", "shutdown", {}),
            ("remind me in 10 seconds to stretch", "set_time_reminder",
             {"message": "stretch", "in_seconds": 10}),
        ]
        for phrase, expected_tool, expected_args in cases:
            with self.subTest(phrase=phrase):
                intent = assistant1.local_tool_intent(phrase)
                self.assertEqual(
                    intent[0], expected_tool, msg=f"{phrase!r} -> {intent}"
                )
                for k, v in expected_args.items():
                    self.assertEqual(
                        intent[1].get(k), v,
                        msg=f"{phrase!r} mismatch on {k}: {intent}",
                    )


if __name__ == "__main__":
    unittest.main()
