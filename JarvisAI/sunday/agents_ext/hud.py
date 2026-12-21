"""Honest HUD status.

The HUD must never claim an agent is ready when it has no tools, or when its
declared tools are not actually available at runtime:

* ``planned``  -- defined, but declares no tools yet
* ``degraded`` -- some declared tools are unavailable
* ``ready``    -- declares tools and all of them are available
"""

from __future__ import annotations

from typing import Iterable, Sequence

from .schema import AgentSpec


def hud_status(
    specs: Sequence[AgentSpec], available_tools: Iterable[str]
) -> list[dict]:
    available = set(available_tools)
    entries = []
    for spec in specs:
        missing = sorted(set(spec.tools) - available)
        if not spec.tools:
            status, detail = "planned", "no tools wired yet"
        elif missing:
            status, detail = "degraded", f"missing tools: {', '.join(missing)}"
        else:
            status, detail = "ready", f"{len(spec.tools)} tool(s) available"
        entries.append({
            "agent": spec.name,
            "status": status,
            "detail": detail,
            "tools": list(spec.tools),
            "missing_tools": missing,
            "scopes": list(spec.scopes),
            "max_steps": spec.max_steps,
        })
    return entries
