import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
import assistant1
from sunday.plugins import PluginContext
from plugins.privacy import Plugin as PrivacyPlugin
from plugins.personal_notes import Plugin as PersonalNotesPlugin


class PrivacyPluginTests(unittest.TestCase):
    def test_guest_wifi_never_speaks_password_and_profiles_isolate_data(self):
        state = {"profile": "default", "muted": False}
        with tempfile.TemporaryDirectory() as tmp:
            priv_ctx = PluginContext(
                "privacy",
                Path(tmp) / "privacy",
                permissions={"mic", "files"},
                active_profile=lambda: state["profile"],
                set_active_profile=lambda p: state.__setitem__("profile", p),
                set_privacy_mute=lambda m: state.__setitem__("muted", bool(m)),
                is_privacy_muted=lambda: state["muted"],
            )
            priv = PrivacyPlugin()
            priv.setup(priv_ctx)

            self.assertTrue(priv.handle("guest_wifi_helper", {"action": "set", "ssid": "GuestNet", "password": "SecretGuestPassword"}).ok)
            shared = priv.handle("guest_wifi_helper", {"action": "share"})
            self.assertNotIn("SecretGuestPassword", shared.speech)
            self.assertIn("SecretGuestPassword", shared.display)

            notes_ctx = PluginContext(
                "personal_notes",
                Path(tmp) / "personal_notes",
                permissions={"files"},
                active_profile=lambda: state["profile"],
                set_active_profile=lambda p: state.__setitem__("profile", p),
            )
            notes = PersonalNotesPlugin()
            notes.setup(notes_ctx)

            priv.handle("voice_profile_manager", {"action": "switch", "profile_name": "Alice"})
            notes.handle("take_voice_note", {"title": "Alice Note", "content": "Alice secret note"})

            priv.handle("voice_profile_manager", {"action": "switch", "profile_name": "Bob"})
            bob_notes = notes.handle("search_notes", {})
            self.assertEqual(bob_notes.data["notes"], [])

            priv.handle("voice_profile_manager", {"action": "switch", "profile_name": "Alice"})
            alice_notes = notes.handle("search_notes", {})
            self.assertEqual(len(alice_notes.data["notes"]), 1)

            stopped = priv.handle("privacy_switch", {"action": "stop"})
            self.assertTrue(stopped.ok)
            self.assertTrue(state["muted"])

    def test_runtime_privacy_switch_stops_mic_capture(self):
        with (
            patch.object(assistant1, "mic_muted", False),
            patch.object(assistant1, "notify_gui") as notify,
        ):
            res = assistant1.tool_registry.execute("privacy_switch", {"action": "stop"})
            self.assertTrue(res.ok)
            self.assertTrue(assistant1.mic_muted)
            notify.assert_called_with("idle", mic_muted=True)


if __name__ == "__main__":
    unittest.main()
