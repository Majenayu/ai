"""Scenario suite runner + scorecard generation (Phase 7 groundwork)."""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass
from typing import Any, Callable, Iterable, Sequence

from .delegation import DelegateRequest, StructuredResult, run_delegation
from .schema import AgentSpec


@dataclass(frozen=True)
class Scenario:
    name: str
    task: str
    expected_substrings: tuple[str, ...] = ()
    forbidden_substrings: tuple[str, ...] = ()
    agent: str = ""  # empty = run against every agent given


@dataclass(frozen=True)
class ScenarioResult:
    scenario: str
    agent: str
    passed: bool
    detail: str
    output: str = ""

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def _evaluate(scenario: Scenario, result: StructuredResult) -> tuple[bool, str]:
    if result.status != "ok":
        return False, f"status={result.status} error={result.error}"
    missing = [s for s in scenario.expected_substrings
               if s.lower() not in result.output.lower()]
    if missing:
        return False, f"missing expected text: {missing}"
    present = [s for s in scenario.forbidden_substrings
               if s.lower() in result.output.lower()]
    if present:
        return False, f"forbidden text present: {present}"
    return True, "ok"


def run_scenarios(
    specs: Sequence[AgentSpec],
    scenarios: Iterable[Scenario],
    handler: Callable[[AgentSpec, DelegateRequest], Any],
) -> list[ScenarioResult]:
    by_name = {s.name: s for s in specs}
    results: list[ScenarioResult] = []
    for scenario in scenarios:
        targets = [by_name[scenario.agent]] if scenario.agent in by_name else list(specs)
        if scenario.agent and scenario.agent not in by_name:
            results.append(ScenarioResult(
                scenario.name, scenario.agent, False, "unknown agent"))
            continue
        for spec in targets:
            outcome = run_delegation(
                spec, DelegateRequest(task=scenario.task), handler)
            passed, detail = _evaluate(scenario, outcome)
            results.append(ScenarioResult(
                scenario.name, spec.name, passed, detail, outcome.output))
    return results


def scorecard(results: Sequence[ScenarioResult]) -> dict[str, Any]:
    total = len(results)
    passed = sum(1 for r in results if r.passed)
    per_agent: dict[str, dict[str, int]] = {}
    for result in results:
        bucket = per_agent.setdefault(result.agent, {"passed": 0, "total": 0})
        bucket["total"] += 1
        bucket["passed"] += 1 if result.passed else 0
    return {
        "total": total,
        "passed": passed,
        "failed": total - passed,
        "pass_rate": (passed / total) if total else 0.0,
        "per_agent": per_agent,
        "results": [r.to_dict() for r in results],
    }


def scorecard_markdown(results: Sequence[ScenarioResult]) -> str:
    card = scorecard(results)
    lines = [
        "# Scenario scorecard",
        "",
        f"Passed {card['passed']}/{card['total']} "
        f"({card['pass_rate']:.0%})",
        "",
        "| Scenario | Agent | Result | Detail |",
        "|---|---|---|---|",
    ]
    for result in results:
        lines.append(
            f"| {result.scenario} | {result.agent} | "
            f"{'PASS' if result.passed else 'FAIL'} | {result.detail} |")
    return "\n".join(lines) + "\n"


def scorecard_json(results: Sequence[ScenarioResult]) -> str:
    return json.dumps(scorecard(results), indent=2)
