"""Plan data model, limits, result references and structural validation.

A plan is an ordered list of steps. Each step names one registered tool and
its arguments. An argument value may be a reference to an earlier step's
stored result: ``{"$ref": "s1.data.event_id"}``. The executor resolves
references from the task store, never from model text.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
import re
from typing import Any

REF_KEY = "$ref"
STEP_ID_RE = re.compile(r"^[a-z][a-z0-9_]{0,31}$")
REF_PATH_RE = re.compile(r"^([a-z][a-z0-9_]{0,31})\.(ok|speech|display|data(?:\.[A-Za-z0-9_]{1,64}){0,6})$")


@dataclass(frozen=True)
class Limits:
    """Engine limits. All are enforced in code."""

    max_steps: int = 8
    max_tool_calls: int = 20
    max_retries_per_step: int = 2
    step_timeout_s: float = 30.0
    task_timeout_s: float = 300.0
    max_output_chars: int = 4000
    max_replans: int = 2
    approval_timeout_s: float = 60.0
    max_observation_chars: int = 1500

    @classmethod
    def from_dict(cls, values: dict[str, Any] | None) -> "Limits":
        values = dict(values or {})
        known = {key: values[key] for key in cls.__dataclass_fields__ if key in values}
        return cls(**known)


@dataclass
class PlanStep:
    id: str
    tool: str
    arguments: dict[str, Any] = field(default_factory=dict)
    depends_on: list[str] = field(default_factory=list)
    expected: str = ""
    why: str = ""

    @classmethod
    def from_dict(cls, value: dict[str, Any]) -> "PlanStep":
        return cls(
            id=str(value.get("id", "")),
            tool=str(value.get("tool", "")),
            arguments=dict(value.get("arguments") or {}),
            depends_on=[str(item) for item in value.get("depends_on") or []],
            expected=str(value.get("expected", ""))[:300],
            why=str(value.get("why", ""))[:300],
        )


@dataclass
class Plan:
    goal: str
    steps: list[PlanStep]
    questions: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, value: dict[str, Any]) -> "Plan":
        return cls(
            goal=str(value.get("goal", "")),
            steps=[PlanStep.from_dict(item) for item in value.get("steps") or []],
            questions=[str(q) for q in value.get("questions") or []],
        )


def iter_refs(value: Any):
    """Yield every reference path inside an argument structure."""
    if isinstance(value, dict):
        if set(value) == {REF_KEY}:
            yield str(value[REF_KEY])
            return
        for item in value.values():
            yield from iter_refs(item)
    elif isinstance(value, list):
        for item in value:
            yield from iter_refs(item)


def ref_step_id(path: str) -> str | None:
    match = REF_PATH_RE.match(path)
    return match.group(1) if match else None


class UnresolvedReference(LookupError):
    pass


def resolve_refs(value: Any, results: dict[str, dict[str, Any]]) -> Any:
    """Replace every {"$ref": ...} with the stored value it points to."""
    if isinstance(value, dict):
        if set(value) == {REF_KEY}:
            return _lookup(str(value[REF_KEY]), results)
        return {key: resolve_refs(item, results) for key, item in value.items()}
    if isinstance(value, list):
        return [resolve_refs(item, results) for item in value]
    return value


def _lookup(path: str, results: dict[str, dict[str, Any]]) -> Any:
    match = REF_PATH_RE.match(path)
    if not match:
        raise UnresolvedReference(f"Bad reference {path!r}.")
    step_id, field_path = match.group(1), match.group(2)
    if step_id not in results:
        raise UnresolvedReference(f"Step {step_id!r} has no stored result.")
    current: Any = results[step_id]
    for part in field_path.split("."):
        if isinstance(current, dict) and part in current:
            current = current[part]
        else:
            raise UnresolvedReference(f"Reference {path!r} does not exist in the result.")
        if isinstance(current, dict) and current.get("_truncated"):
            raise UnresolvedReference(f"Reference {path!r} points into a truncated result.")
    return current


def validate_structure(plan: Plan, registry: Any, limits: Limits,
                       agent_scope: set[str] | None = None, *,
                       prior_ids: Any = (), reserved_ids: Any = ()) -> list[str]:
    """Code-side checks every plan must pass. Returns a list of error strings.

    Checks: step count, unique well-formed ids, known enabled tools, agent
    scope, argument schema (references allowed in place of values),
    dependencies point to earlier steps, references point to declared
    dependencies, no cycles (implied by "earlier steps only").
    """
    from sunday.plugins.registry import ToolError, validate_arguments

    errors: list[str] = []
    if not plan.steps and not plan.questions:
        errors.append("The plan has no steps and no questions.")
    if len(plan.steps) > limits.max_steps:
        errors.append(f"The plan has {len(plan.steps)} steps; the limit is {limits.max_steps}.")
    # prior_ids: steps that already succeeded (a replan may reference them).
    # reserved_ids: every id already used in the task (new ids must differ).
    seen: list[str] = list(prior_ids)
    reserved = set(reserved_ids)
    for index, step in enumerate(plan.steps):
        label = f"step {index + 1} ({step.id or 'no id'})"
        if not STEP_ID_RE.match(step.id):
            errors.append(f"{label}: id must be lowercase letters, digits or _.")
        if step.id in seen or step.id in reserved:
            errors.append(f"{label}: duplicate id.")
        tool = registry.get(step.tool) if step.tool else None
        if tool is None or not getattr(tool, "enabled", False) or getattr(registry, "kill_switch", False):
            errors.append(f"{label}: unknown or disabled tool {step.tool!r}.")
        elif agent_scope is not None and not set(tool.permissions) <= set(agent_scope):
            errors.append(f"{label}: tool {step.tool!r} is outside this agent's scope.")
        for dep in step.depends_on:
            if dep not in seen:
                errors.append(f"{label}: depends on {dep!r}, which is not an earlier step.")
        for path in iter_refs(step.arguments):
            target = ref_step_id(path)
            if target is None:
                errors.append(f"{label}: bad reference {path!r}.")
            elif target not in seen:
                errors.append(f"{label}: reference {path!r} is not to an earlier step.")
            elif target not in step.depends_on:
                errors.append(f"{label}: reference {path!r} must be listed in depends_on.")
        if tool is not None:
            try:
                validate_arguments(tool.parameters, _placeholders(step.arguments, tool.parameters))
            except ToolError as error:
                errors.append(f"{label}: {error}")
        seen.append(step.id)
    return errors


def _placeholders(arguments: Any, schema: dict[str, Any]) -> Any:
    """Replace references with a value of the declared type so the schema
    check can run before results exist. The real value is checked again by
    the registry when the step executes."""
    if isinstance(arguments, dict) and set(arguments) == {REF_KEY}:
        return _example_for(schema)
    if isinstance(arguments, dict):
        props = schema.get("properties", {}) if isinstance(schema, dict) else {}
        return {key: _placeholders(value, props.get(key, {})) for key, value in arguments.items()}
    if isinstance(arguments, list):
        item_schema = schema.get("items", {}) if isinstance(schema, dict) else {}
        return [_placeholders(value, item_schema) for value in arguments]
    return arguments


def _example_for(schema: dict[str, Any]) -> Any:
    kind = schema.get("type") if isinstance(schema, dict) else None
    if "enum" in (schema or {}):
        return schema["enum"][0]
    if kind == "string":
        return "x" * max(1, int(schema.get("minLength", 1)))
    if kind == "integer":
        return int(schema.get("minimum", 1))
    if kind == "number":
        return float(schema.get("minimum", 1))
    if kind == "boolean":
        return True
    if kind == "array":
        item = _example_for(schema.get("items", {}) or {})
        return [item] * max(0, int(schema.get("minItems", 0)))
    if kind == "object":
        return {}
    return "x"
