"""Phase 6: agent definitions, delegation, scenarios, honest HUD status."""

from .delegation import DelegateRequest, StructuredResult, run_delegation
from .hud import hud_status
from .scenarios import (
    Scenario,
    ScenarioResult,
    run_scenarios,
    scorecard,
    scorecard_json,
    scorecard_markdown,
)
from .schema import (
    AgentSpec,
    AgentValidationError,
    coverage_report,
    validate_agent,
    validate_agents,
)

__all__ = [
    "AgentSpec", "AgentValidationError", "DelegateRequest", "Scenario",
    "ScenarioResult", "StructuredResult", "coverage_report", "hud_status",
    "run_delegation", "run_scenarios", "scorecard", "scorecard_json",
    "scorecard_markdown", "validate_agent",
    "validate_agents",
]
