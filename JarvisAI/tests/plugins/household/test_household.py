import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
from sunday.plugins import PluginContext
from plugins.household import Plugin as HouseholdPlugin


class HouseholdPluginTests(unittest.TestCase):
    def test_laundry_chores_packing_move_wardrobe_care_manuals_and_errands(self):
        with tempfile.TemporaryDirectory() as tmp:
            ctx = PluginContext("household", tmp, permissions={"files", "notifications"})
            plugin = HouseholdPlugin()
            plugin.setup(ctx)

            self.assertIn("cold water", plugin.handle("laundry_helper", {"topic": "coffee stain"}).speech)
            setup = plugin.handle("cleaning_planner", {"action": "setup", "chores": ["Dishes", "Vacuum"], "members": ["Alex", "Sam"]})
            rot = plugin.handle("cleaning_planner", {"action": "rotate"})
            self.assertNotEqual(setup.data["assignments"][0]["member"], rot.data["assignments"][0]["member"])

            pack = plugin.handle("packing_helper", {"destination": "London", "days": 4, "weather": "rainy"})
            self.assertIn("Compact umbrella", pack.data["items"])

            self.assertTrue(plugin.handle("move_planner", {"action": "init"}).ok)
            self.assertTrue(plugin.handle("move_planner", {"action": "complete", "step": "movers"}).ok)

            self.assertIn("umbrella", plugin.handle("wardrobe_advisor", {"temp_c": 14, "rain": True, "occasion": "work"}).speech)
            self.assertTrue(plugin.handle("plant_carer", {"action": "add", "plant": "Fern", "interval_days": 3}).ok)
            self.assertTrue(plugin.handle("pet_carer", {"action": "add", "pet_name": "Buddy", "task": "Vet checkup"}).ok)
            self.assertTrue(plugin.handle("car_care_reminder", {"action": "add", "item": "Oil change", "due_date": "2027-01-10"}).ok)
            self.assertTrue(plugin.handle("home_maintenance_reminder", {"action": "add", "task": "AC filter", "due_date": "2027-02-01"}).ok)
            self.assertTrue(plugin.handle("manual_finder", {"action": "save", "device": "Washer", "location": "D:/manuals/washer.pdf"}).ok)
            self.assertIn("washer.pdf", plugin.handle("manual_finder", {"device": "Washer"}).speech)

            batched = plugin.handle("errand_batcher", {"errands": ["Buy milk", "Pick up parcel at post office", "Buy bread"]})
            self.assertEqual(len(batched.data["groups"]["grocery"]), 2)


if __name__ == "__main__":
    unittest.main()
