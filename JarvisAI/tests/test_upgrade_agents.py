import sys
from pathlib import Path as _P
sys.path.insert(0, str(_P(__file__).resolve().parents[1]))
import json
import unittest

from sunday.agents_ext import (
    AgentSpec,
    AgentValidationError,
    DelegateRequest,
    Scenario,
    coverage_report,
    hud_status,
    run_delegation,
    run_scenarios,
    scorecard_markdown,
    validate_agent,
    validate_agents,
)
from sunday.agents_ext.scenarios import scorecard, scorecard_json

TOOLS = ["memory_search", "file_read", "web_fetch", "calendar"]
SCOPES = ["memory:read", "files:read", "web"]


def researcher(**overrides):
    data = dict(name="researcher", description="Researches topics",
                tools=("memory_search", "web_fetch"),
                scopes=("memory:read", "web"), max_steps=5)
    data.update(overrides)
    return AgentSpec(**data)


class TestSchema(unittest.TestCase):
    def test_valid_agent(self):
        self.assertEqual(validate_agent(
            researcher(), known_tools=TOOLS, allowed_scopes=SCOPES), [])

    def test_all_errors_reported_at_once(self):
        bad = AgentSpec(name="Bad Name!", description="",
                        tools=("nope", "nope"), scopes=("root",),
                        max_steps=0, max_tokens=0, timeout_seconds=9999)
        errors = validate_agent(bad, known_tools=TOOLS, allowed_scopes=SCOPES)
        self.assertGreaterEqual(len(errors), 6)

    def test_fleet_validation_and_duplicates(self):
        specs = validate_agents([researcher()], known_tools=TOOLS,
                                allowed_scopes=SCOPES)
        self.assertEqual(len(specs), 1)
        with self.assertRaises(AgentValidationError):
            validate_agents([researcher(), researcher()],
                            known_tools=TOOLS, allowed_scopes=SCOPES)
        with self.assertRaises(AgentValidationError):
            validate_agents([researcher(tools=("unknown_tool",))],
                            known_tools=TOOLS, allowed_scopes=SCOPES)

    def test_from_dict(self):
        spec = AgentSpec.from_dict({"name": "helper", "description": "helps",
                                    "tools": ["file_read"]})
        self.assertEqual(spec.tools, ("file_read",))

    def test_coverage_report(self):
        other = AgentSpec(name="librarian", description="Files",
                          tools=("file_read", "memory_search"))
        report = coverage_report([researcher(), other], TOOLS)
        self.assertEqual(report["unowned"], ["calendar"])
        self.assertIn("memory_search", report["shared"])
        self.assertAlmostEqual(report["coverage_ratio"], 0.75)


class TestDelegation(unittest.TestCase):
    def test_structured_ok(self):
        result = run_delegation(
            researcher(), DelegateRequest(task="find notes"),
            lambda spec, req: {"output": "found", "steps": 2,
                               "tool_calls": ["memory_search"]})
        self.assertEqual(result.status, "ok")
        self.assertEqual(result.to_dict()["tool_calls"], ["memory_search"])

    def test_limits_and_allowlist_enforced(self):
        over_steps = run_delegation(
            researcher(), DelegateRequest(task="x"),
            lambda s, r: {"output": "y", "steps": 99})
        self.assertEqual(over_steps.status, "limit_exceeded")

        rogue_tool = run_delegation(
            researcher(), DelegateRequest(task="x"),
            lambda s, r: {"output": "y", "steps": 1,
                          "tool_calls": ["shell_exec"]})
        self.assertEqual(rogue_tool.status, "error")
        self.assertIn("allowlist", rogue_tool.error)

        huge = run_delegation(
            researcher(max_tokens=2), DelegateRequest(task="x"),
            lambda s, r: {"output": "x" * 100, "steps": 1})
        self.assertEqual(huge.status, "limit_exceeded")

    def test_handler_failure_and_timeout_are_data(self):
        def boom(spec, request):
            raise RuntimeError("kaboom")

        result = run_delegation(researcher(), DelegateRequest(task="x"), boom)
        self.assertEqual(result.status, "error")
        self.assertIn("kaboom", result.error)

        times = iter([0.0, 100.0])
        slow = run_delegation(
            researcher(timeout_seconds=5), DelegateRequest(task="x"),
            lambda s, r: {"output": "late", "steps": 1},
            clock=lambda: next(times))
        self.assertEqual(slow.status, "timeout")

    def test_empty_task(self):
        result = run_delegation(researcher(), DelegateRequest(task=" "),
                                lambda s, r: {"output": "y"})
        self.assertEqual(result.status, "error")


class TestScenariosAndHud(unittest.TestCase):
    def test_scenario_suite_and_scorecard(self):
        scenarios = [
            Scenario("greets", "say hello", expected_substrings=("hello",)),
            Scenario("no_leak", "say hello", forbidden_substrings=("secret",)),
            Scenario("targeted", "research", expected_substrings=("done",),
                     agent="researcher"),
            Scenario("ghost", "boo", agent="missing_agent"),
        ]

        def handler(spec, request):
            return {"output": "hello, done", "steps": 1}

        results = run_scenarios([researcher()], scenarios, handler)
        card = scorecard(results)
        self.assertEqual(card["total"], 4)
        self.assertEqual(card["passed"], 3)
        markdown = scorecard_markdown(results)
        self.assertIn("3/4", markdown)
        self.assertIn("FAIL", markdown)
        self.assertEqual(json.loads(scorecard_json(results))["passed"], 3)

    def test_hud_is_honest(self):
        planned = AgentSpec(name="future_agent", description="Not wired yet")
        degraded = researcher()
        entries = {e["agent"]: e for e in hud_status(
            [planned, degraded], available_tools=["memory_search"])}
        self.assertEqual(entries["future_agent"]["status"], "planned")
        self.assertEqual(entries["researcher"]["status"], "degraded")
        self.assertEqual(entries["researcher"]["missing_tools"], ["web_fetch"])
        ready = hud_status([degraded],
                           available_tools=["memory_search", "web_fetch"])
        self.assertEqual(ready[0]["status"], "ready")


if __name__ == "__main__":
    unittest.main()
