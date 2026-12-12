import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
from sunday.plugins import PluginContext
from sunday.plugins.registry import PluginRegistry, ToolError, ToolSpec
from plugins.calendar import Plugin as CalendarPlugin


SAMPLE_ICS = """BEGIN:VCALENDAR
BEGIN:VEVENT
SUMMARY:Flight to Bengaluru
DTSTART:20261220T083000
DTEND:20261220T110000
END:VEVENT
END:VCALENDAR"""


class CalendarPluginTests(unittest.TestCase):
    def test_local_cache_clashes_slot_ics_and_family(self):
        with tempfile.TemporaryDirectory() as tmp:
            ctx = PluginContext("calendar", tmp, permissions={"calendar", "files", "network"})
            plugin = CalendarPlugin()
            plugin.setup(ctx)

            with patch("plugins.calendar.skills._google_calendar_service", return_value=None):
                e1 = plugin.handle("create_calendar_event", {"title": "Standup", "start_iso": "2026-12-15T09:00:00", "duration_minutes": 60})
                e2 = plugin.handle("create_calendar_event", {"title": "Dentist", "start_iso": "2026-12-15T09:30:00", "duration_minutes": 30})
                self.assertTrue(e1.ok and e2.ok)
                self.assertEqual(e2.data["clashes"], 1)

                clashes = plugin.handle("detect_calendar_clashes", {"date_str": "2026-12-15"})
                self.assertEqual(len(clashes.data["clashes"]), 1)

                slot = plugin.handle("find_free_slot", {"date_str": "2026-12-15", "duration_minutes": 30})
                self.assertTrue(slot.ok)
                self.assertEqual(slot.data["start_iso"], "2026-12-15T10:00:00")

                imported = plugin.handle("import_calendar_ics", {"ics_text": SAMPLE_ICS})
                self.assertEqual(len(imported.data["imported"]), 1)

                self.assertTrue(plugin.handle("manage_family_calendar", {"action": "add", "title": "Dinner", "start_iso": "2026-12-15T19:00:00", "member": "all"}).ok)
                fam = plugin.handle("manage_family_calendar", {"action": "list"})
                self.assertEqual(len(fam.data["events"]), 1)

    def test_google_calendar_sync_and_spoken_confirmation_for_reschedule(self):
        with tempfile.TemporaryDirectory() as tmp:
            ctx = PluginContext("calendar", tmp, permissions={"calendar", "files", "network"})
            plugin = CalendarPlugin()
            plugin.setup(ctx)

            mock_service = MagicMock()
            mock_service.events.return_value.insert.return_value.execute.return_value = {"id": "gcal_123"}
            mock_service.events.return_value.patch.return_value.execute.return_value = {"id": "gcal_123"}

            with patch("plugins.calendar.skills._google_calendar_service", return_value=mock_service):
                created = plugin.handle("create_calendar_event", {"title": "Review", "start_iso": "2026-12-16T14:00:00", "attendees": ["alex@example.com"]})
                self.assertTrue(created.data["synced"])
                self.assertEqual(created.data["event_id"], "gcal_123")

                registry = PluginRegistry(enforce_confirmations=True)
                registry.register(ToolSpec(
                    name="reschedule_meeting",
                    description="Move meeting",
                    parameters={
                        "type": "object",
                        "properties": {
                            "event_id": {"type": "string"},
                            "new_start_iso": {"type": "string"},
                        },
                        "required": ["event_id", "new_start_iso"],
                        "additionalProperties": False,
                    },
                    run=lambda **kw: plugin.handle("reschedule_meeting", kw),
                    requires_confirmation=True,
                    risk="confirm",
                ))
                with self.assertRaisesRegex(ToolError, "spoken confirmation"):
                    registry.run("reschedule_meeting", {"event_id": "gcal_123", "new_start_iso": "2026-12-16T16:00:00"})

                res = registry.execute("reschedule_meeting", {"event_id": "gcal_123", "new_start_iso": "2026-12-16T16:00:00"}, spoken_confirmation=True)
                self.assertTrue(res.ok)
                mock_service.events.return_value.patch.assert_called_once()


if __name__ == "__main__":
    unittest.main()
