import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from hud_bridge import HudBridge, start_process, stop_process


class HudBridgeTests(unittest.TestCase):
    def test_poll_reads_complete_events_and_retains_partial_line(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            events_path = root / "events.jsonl"
            events_path.write_bytes(
                b'{"action":"listening","mic_level":0.2}\n{"action":"thinking"'
            )
            bridge = HudBridge(root, events_path=events_path, start_at_end=False)

            first = bridge.poll()
            self.assertEqual(len(first["events"]), 1)
            self.assertEqual(first["events"][0]["mic_level"], 0.2)

            with events_path.open("ab") as stream:
                stream.write(b'}\n')
            second = bridge.poll()
            self.assertEqual(second["events"], [{"action": "thinking"}])

    def test_poll_skips_malformed_records_but_advances(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            events_path = root / "events.jsonl"
            events_path.write_text(
                '{"action":"idle"}\nnot-json\n{"action":"speaking"}\n',
                encoding="utf-8",
            )
            bridge = HudBridge(root, events_path=events_path, start_at_end=False)

            result = bridge.poll()
            self.assertEqual(
                [event["action"] for event in result["events"]],
                ["idle", "speaking"],
            )
            self.assertEqual(bridge.poll()["events"], [])

    def test_text_command_is_written_atomically_to_backend_queue(self):
        with tempfile.TemporaryDirectory() as directory:
            bridge = HudBridge(directory)

            self.assertTrue(bridge.send_text("  hello Sunday  "))
            self.assertFalse(bridge.send_text(" "))
            command_files = list((Path(directory) / "sunday_commands").glob("*.json"))

            self.assertEqual(len(command_files), 1)
            self.assertEqual(
                json.loads(command_files[0].read_text(encoding="utf-8")),
                {"type": "send", "text": "hello Sunday"},
            )
            self.assertFalse(list((Path(directory) / "sunday_commands").glob("*.tmp")))

    def test_activate_once_and_settings_use_existing_backend_protocol(self):
        with tempfile.TemporaryDirectory() as directory:
            bridge = HudBridge(directory)

            bridge.activate_once()
            settings = bridge.set_settings({
                "wake_word_threshold": 0.7,
                "voice_speed": 190,
                "mic_device": "Realtek",
                "reduced_motion": True,
            })
            commands = [
                json.loads(path.read_text(encoding="utf-8"))
                for path in sorted((Path(directory) / "sunday_commands").glob("*.json"))
            ]

            self.assertEqual(commands[0], {"type": "mute_mic", "muted": False})
            self.assertEqual(commands[1], {"type": "activate_once"})
            self.assertEqual(commands[2]["type"], "settings")
            self.assertEqual(commands[2]["settings"]["mic_device"], "Realtek")
            self.assertEqual(settings["wake_word_threshold"], 0.7)
            self.assertTrue(settings["reduced_motion"])

    def test_saved_settings_are_read_with_defaults_and_bounds(self):
        with tempfile.TemporaryDirectory() as directory:
            bridge = HudBridge(directory)
            settings = bridge.set_settings({
                "wake_word_threshold": 3,
                "voice_speed": 1000,
                "chime_enabled": False,
            })

            self.assertEqual(settings["wake_word_threshold"], 0.99)
            self.assertEqual(settings["voice_speed"], 300)
            self.assertFalse(bridge.get_settings()["chime_enabled"])
            self.assertFalse(bridge.get_settings()["reduced_motion"])

    def test_demo_mode_uses_labelled_synthetic_events_without_writing_commands(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            bridge = HudBridge(root, demo=True, demo_state="listening")

            snapshot = bridge.poll()
            self.assertTrue(snapshot["demo"])
            self.assertEqual(snapshot["status"]["action"], "listening")
            self.assertTrue(snapshot["events"][0]["demo"])
            self.assertIsInstance(snapshot["status"]["mic_level"], float)
            self.assertFalse(bridge.send_text("should not send"))
            self.assertFalse(bridge.activate_once())
            self.assertEqual(bridge.get_history(), [])
            bridge.set_settings({"reduced_motion": True})

            self.assertFalse((root / "sunday_commands").exists())
            self.assertFalse((root / "sunday_settings.json").exists())


class ProcessHelperTests(unittest.TestCase):
    def test_start_process_uses_injected_factory(self):
        factory = Mock(return_value="started")

        result = start_process(["child.py"], popen=factory, cwd="work")

        self.assertEqual(result, "started")
        factory.assert_called_once_with(["child.py"], cwd="work")

    def test_stop_process_waits_for_graceful_exit(self):
        process = Mock()
        process.poll.side_effect = [None, 0]

        stop_process(process, timeout=1.5)

        process.terminate.assert_called_once_with()
        process.wait.assert_called_once_with(timeout=1.5)
        process.kill.assert_not_called()

    def test_stop_process_kills_only_after_timeout(self):
        process = Mock()
        process.poll.return_value = None
        process.wait.side_effect = [subprocess.TimeoutExpired("child", 0.1), None]

        stop_process(process, timeout=0.1)

        process.terminate.assert_called_once_with()
        process.kill.assert_called_once_with()
        self.assertEqual(process.wait.call_count, 2)


if __name__ == "__main__":
    unittest.main()
