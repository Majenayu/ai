import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
from sunday.plugins import PluginContext
from plugins.cooking import Plugin as CookingPlugin


class CookingPluginTests(unittest.TestCase):
    def test_meal_plan_groceries_steps_scaling_fridge_and_units(self):
        with tempfile.TemporaryDirectory() as tmp:
            ctx = PluginContext("cooking", tmp, permissions={"files"})
            plugin = CookingPlugin()
            plugin.setup(ctx)

            plan = plugin.handle("plan_weekly_meals", {"favorites": ["Omelette", "Vegetable Pasta"]})
            self.assertEqual(len(plan.data["meal_plan"]), 7)
            groceries = plugin.handle("build_grocery_list", {})
            self.assertIn("eggs", groceries.data["groceries"])

            self.assertTrue(plugin.handle("read_recipe_step", {"action": "load", "title": "Toast", "steps": ["Slice bread", "Toast it"]}).ok)
            s2 = plugin.handle("read_recipe_step", {"action": "next"})
            self.assertEqual(s2.data["step_number"], 2)

            scaled = plugin.handle("scale_recipe", {"base_servings": 2, "target_servings": 6, "ingredients": [{"name": "flour", "amount": 1.5, "unit": "cups"}]})
            self.assertEqual(scaled.data["ingredients"][0]["amount"], 4.5)

            chef = plugin.handle("fridge_chef", {"ingredients": ["eggs", "cheese", "spinach", "milk", "butter"]})
            self.assertEqual(chef.data["suggestions"][0]["dish"], "Omelette")

            conv = plugin.handle("convert_kitchen_units", {"value": 350, "from_unit": "F", "to_unit": "C"})
            self.assertAlmostEqual(conv.data["value"], 176.67, places=2)


if __name__ == "__main__":
    unittest.main()
