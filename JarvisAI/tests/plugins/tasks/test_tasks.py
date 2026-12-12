import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
from sunday.plugins import PluginContext
from plugins.tasks import Plugin as TasksPlugin


class TasksPluginTests(unittest.TestCase):
    def test_todo_sorting_breakdown_rollover_shopping_and_chores(self):
        with tempfile.TemporaryDirectory() as tmp:
            ctx = PluginContext("tasks", tmp, permissions={"files"})
            plugin = TasksPlugin()
            plugin.setup(ctx)

            t1 = plugin.handle("manage_todo", {"action": "add", "title": "Buy stamp", "priority": "low", "due_date": "2026-12-12"})
            t2 = plugin.handle("manage_todo", {"action": "add", "title": "Submit report", "priority": "high", "due_date": "2026-12-12"})
            self.assertTrue(t1.ok and t2.ok)

            sorted_res = plugin.handle("sort_tasks_by_priority", {})
            self.assertEqual(sorted_res.data["tasks"][0]["title"], "Submit report")

            broken = plugin.handle("break_down_task", {"title": "Submit report", "steps": ["Draft", "Review", "Send"]})
            self.assertEqual(len(broken.data["steps"]), 3)

            due = plugin.handle("read_due_today", {"today_date": "2026-12-12"})
            self.assertEqual(len(due.data["tasks"]), 2)

            self.assertTrue(plugin.handle("manage_todo", {"action": "complete", "task_id": t2.data["task_id"]}).ok)
            rolled = plugin.handle("roll_unfinished_tasks", {"today_date": "2026-12-12"})
            self.assertEqual(rolled.data["moved"], 1)
            self.assertEqual(rolled.data["new_due_date"], "2026-12-13")

            self.assertTrue(plugin.handle("manage_shopping_list", {"action": "add", "item": "Apples", "quantity": "6"}).ok)
            self.assertTrue(plugin.handle("note_restock", {"item": "Milk"}).ok)
            shop = plugin.handle("manage_shopping_list", {"action": "list"})
            self.assertEqual(len(shop.data["items"]), 2)

            self.assertTrue(plugin.handle("chore_reward_tracker", {"action": "award", "kid_name": "Maya", "chore": "Dishes", "points": 15}).ok)
            redeemed = plugin.handle("chore_reward_tracker", {"action": "redeem", "kid_name": "Maya", "points": 5})
            self.assertEqual(redeemed.data["points"], 10)


if __name__ == "__main__":
    unittest.main()
