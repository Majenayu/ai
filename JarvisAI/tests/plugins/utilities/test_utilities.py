import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
from sunday.plugins import PluginContext
from plugins.utilities import Plugin as UtilitiesPlugin


class UtilitiesPluginTests(unittest.TestCase):
    def test_utilities_calculators_converters_timezones_and_apis(self):
        with tempfile.TemporaryDirectory() as tmp:
            ctx = PluginContext("utilities", tmp, permissions={"network", "files"})
            plugin = UtilitiesPlugin()
            plugin.setup(ctx)

            self.assertIn("Pros", plugin.handle("pros_cons_weigher", {"topic": "Bike", "pros": ["Cheap", "Healthy"], "cons": ["Rain"]}).speech)
            self.assertIn(plugin.handle("random_picker", {"mode": "coin"}).data["result"], {"Heads", "Tails"})
            self.assertTrue(plugin.handle("daily_quote", {}).ok)
            self.assertTrue(plugin.handle("etiquette_advisor", {"situation": "decline an invite"}).ok)
            self.assertIn("shiv-AWN", plugin.handle("name_pronouncer", {"word": "Siobhan"}).speech)
            self.assertIn("C, A, T", plugin.handle("spelling_helper", {"word": "cat"}).speech)

            dict_resp = Mock(status_code=200, json=lambda: [{"meanings": [{"definitions": [{"definition": "happy chance", "example": "pure serendipity"}], "synonyms": ["luck"], "antonyms": ["misfortune"]}]}])
            with patch("plugins.utilities.skills.requests.get", return_value=dict_resp):
                self.assertIn("happy chance", plugin.handle("dictionary_lookup", {"word": "serendipity"}).speech)
                self.assertIn("luck", plugin.handle("thesaurus_lookup", {"word": "serendipity"}).speech)

            conv = plugin.handle("unit_converter", {"value": 10, "from_unit": "km", "to_unit": "miles"})
            self.assertAlmostEqual(conv.data["value"], 6.2137, places=3)

            fx_resp = Mock(status_code=200, json=lambda: {"rates": {"EUR": 92.5}})
            with patch("plugins.utilities.skills.requests.get", return_value=fx_resp):
                fx = plugin.handle("currency_converter", {"amount": 100, "from_currency": "USD", "to_currency": "EUR"})
                self.assertEqual(fx.data["converted"], 92.5)

            tz = plugin.handle("timezone_meeting_planner", {"timezones": ["America/New_York", "Europe/London"], "date_str": "2026-12-12"})
            self.assertTrue(tz.ok)
            self.assertTrue(tz.data["slots"])

            self.assertEqual(plugin.handle("voice_calculator", {"expression": "18 percent of 250"}).data["result"], 45.0)
            self.assertEqual(plugin.handle("date_calculator", {"start_date": "2026-12-12", "end_date": "2027-01-01"}).data["days"], 20)
            self.assertEqual(plugin.handle("age_calculator", {"birth_date": "2000-01-01", "as_of_date": "2026-12-12"}).data["years"], 26)
            self.assertEqual(plugin.handle("tip_calculator", {"bill_amount": 100, "tip_percent": 20, "split_ways": 2}).data["per_person"], 60.0)
            self.assertTrue(plugin.handle("holiday_checker", {"country": "US", "year": 2026}).data["holidays"])
            self.assertTrue(plugin.handle("daily_tip", {}).ok)
            self.assertTrue(plugin.handle("word_of_the_day", {}).ok)


if __name__ == "__main__":
    unittest.main()
