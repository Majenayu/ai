"""Agent schema validation: tool allowlist, scope, and hard limits.

An agent may only declare tools that exist, scopes that are permitted, and
limits inside sane bounds.  Validation returns *all* problems at once so a
broken definition can be fixed in one pass.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Iterable, Optional, Sequence

_NAME_RE = re.compile(r"^[a-z][a-z0-9_\-]{1,63}$")
MAX_STEPS_LIMIT = 100
MAX_TIMEOUT_SECONDS = 600.0


class AgentValidationError(ValueError):
    def __init__(self, agent: str, errors: Sequence[str]) -> None:
        self.agent = agent
        self.errors = list(errors)
        super().__init__(f"invalid agent {agent!r}: " + "; ".join(self.errors))


@dataclass(frozen=True)
class AgentSpec:
    name: str
    description: str = ""
    tools: tuple[str, ...] = ()
    scopes: tuple[str, ...] = ()
    max_steps: int = 10
    max_tokens: int = 4000
    timeout_seconds: float = 60.0
    can_delegate: bool = False

    @classmethod
    def from_dict(cls, data: dict) -> "AgentSpec":
        return cls(
            name=str(data.get("name", "")),
            description=str(data.get("description", "")),
            tools=tuple(data.get("tools", []) or []),
            scopes=tuple(data.get("scopes", []) or []),
            max_steps=int(data.get("max_steps", 10)),
            max_tokens=int(data.get("max_tokens", 4000)),
            timeout_seconds=float(data.get("timeout_seconds", 60.0)),
            can_delegate=bool(data.get("can_delegate", False)),
        )


def validate_agent(
    spec: AgentSpec,
    *,
    known_tools: Optional[Iterable[str]] = None,
    allowed_scopes: Optional[Iterable[str]] = None,
) -> list[str]:
    """Return the list of validation errors (empty means valid)."""
    errors: list[str] = []
    if not _NAME_RE.match(spec.name or ""):
        errors.append("name must be lowercase slug (a-z, 0-9, _ or -), 2-64 chars")
    if not spec.description.strip():
        errors.append("description must not be empty")
    if len(set(spec.tools)) != len(spec.tools):
        errors.append("tools contain duplicates")
    if known_tools is not None:
        unknown = sorted(set(spec.tools) - set(known_tools))
        if unknown:
            errors.append(f"unknown tools (not in allowlist): {unknown}")
    if allowed_scopes is not None:
        bad = sorted(set(spec.scopes) - set(allowed_scopes))
        if bad:
            errors.append(f"scopes not permitted: {bad}")
    if not 1 <= spec.max_steps <= MAX_STEPS_LIMIT:
        errors.append(f"max_steps must be within 1..{MAX_STEPS_LIMIT}")
    if spec.max_tokens <= 0:
        errors.append("max_tokens must be positive")
    if not 0 < spec.timeout_seconds <= MAX_TIMEOUT_SECONDS:
        errors.append(f"timeout_seconds must be within (0, {MAX_TIMEOUT_SECONDS}]")
    return errors


def validate_agents(
    specs: Iterable[AgentSpec],
    *,
    known_tools: Optional[Iterable[str]] = None,
    allowed_scopes: Optional[Iterable[str]] = None,
) -> list[AgentSpec]:
    """Validate a fleet; raises on the first invalid agent or duplicate name."""
    specs = list(specs)
    names = [s.name for s in specs]
    duplicates = sorted({n for n in names if names.count(n) > 1})
    if duplicates:
        raise AgentValidationError(",".join(duplicates), ["duplicate agent names"])
    for spec in specs:
        errors = validate_agent(spec, known_tools=known_tools,
                                allowed_scopes=allowed_scopes)
        if errors:
            raise AgentValidationError(spec.name, errors)
    return specs


def coverage_report(
    specs: Iterable[AgentSpec], all_tools: Iterable[str]
) -> dict:
    """Which tools are owned, unowned, or claimed by multiple agents."""
    owners: dict[str, list[str]] = {}
    for spec in specs:
        for tool in spec.tools:
            owners.setdefault(tool, []).append(spec.name)
    universe = set(all_tools)
    return {
        "owned": {tool: sorted(names) for tool, names in sorted(owners.items())},
        "unowned": sorted(universe - set(owners)),
        "shared": {tool: sorted(names) for tool, names in sorted(owners.items())
                   if len(names) > 1},
        "unknown_claimed": sorted(set(owners) - universe),
        "coverage_ratio": (len(universe & set(owners)) / len(universe)
                           if universe else 1.0),
    }
