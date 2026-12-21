"""Delegation with structured results and enforced limits.

The handler is any callable ``(spec, request) -> dict | StructuredResult``.
Whatever it returns is normalised and checked: steps beyond the agent's
limit, tools outside its allowlist, or output beyond its token budget turn
the result into an explicit error instead of passing silently.  This mirrors
the project's existing structured-result plugin convention.
"""

from __future__ import annotations

import time
from dataclasses import asdict, dataclass, field
from typing import Any, Callable, Optional

from .schema import AgentSpec


@dataclass(frozen=True)
class DelegateRequest:
    task: str
    context: dict[str, Any] = field(default_factory=dict)
    requested_by: str = "orchestrator"


@dataclass(frozen=True)
class StructuredResult:
    agent: str
    status: str  # ok | error | limit_exceeded | timeout
    output: str = ""
    tool_calls: tuple[str, ...] = ()
    steps: int = 0
    error: Optional[str] = None
    elapsed_seconds: float = 0.0

    def to_dict(self) -> dict[str, Any]:
        data = asdict(self)
        data["tool_calls"] = list(self.tool_calls)
        return data


Handler = Callable[[AgentSpec, DelegateRequest], Any]


def run_delegation(
    spec: AgentSpec,
    request: DelegateRequest,
    handler: Handler,
    *,
    clock: Callable[[], float] = time.monotonic,
) -> StructuredResult:
    if not request.task.strip():
        return StructuredResult(spec.name, "error", error="task must not be empty")
    start = clock()
    try:
        raw = handler(spec, request)
    except Exception as exc:  # handler failure is data, not a crash
        return StructuredResult(
            spec.name, "error", error=f"{type(exc).__name__}: {exc}",
            elapsed_seconds=clock() - start)
    elapsed = clock() - start

    if isinstance(raw, StructuredResult):
        result = raw
    elif isinstance(raw, dict):
        result = StructuredResult(
            agent=spec.name,
            status=str(raw.get("status", "ok")),
            output=str(raw.get("output", "")),
            tool_calls=tuple(raw.get("tool_calls", []) or []),
            steps=int(raw.get("steps", 0)),
            error=raw.get("error"),
        )
    else:
        result = StructuredResult(spec.name, "ok", output=str(raw))

    def finish(status: str, error: str) -> StructuredResult:
        return StructuredResult(
            spec.name, status, output=result.output,
            tool_calls=result.tool_calls, steps=result.steps, error=error,
            elapsed_seconds=elapsed)

    if elapsed > spec.timeout_seconds:
        return finish("timeout",
                      f"exceeded timeout {spec.timeout_seconds}s ({elapsed:.2f}s)")
    if result.steps > spec.max_steps:
        return finish("limit_exceeded",
                      f"used {result.steps} steps, limit is {spec.max_steps}")
    unauthorised = sorted(set(result.tool_calls) - set(spec.tools))
    if unauthorised:
        return finish("error", f"tools outside allowlist: {unauthorised}")
    # ~4 chars/token approximation, consistent with memory retrieval caps.
    if len(result.output) > spec.max_tokens * 4:
        return finish("limit_exceeded",
                      f"output exceeds token budget ({spec.max_tokens} tokens)")
    return StructuredResult(
        spec.name, result.status, output=result.output,
        tool_calls=result.tool_calls, steps=result.steps, error=result.error,
        elapsed_seconds=elapsed)
