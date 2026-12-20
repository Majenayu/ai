"""Skill tagging contract and base Plugin adapter for Section 1+ abilities."""

from dataclasses import dataclass
from typing import Any, Callable

from .base import Plugin, PluginContext, PluginHealth, PluginResult
from .registry import ToolError


@dataclass(frozen=True)
class SkillSpec:
    """Declarative metadata for one tagged Sunday skill function."""

    ability_id: str
    name: str
    description: str
    triggers: tuple[str, ...]
    parameters: dict[str, Any]
    permissions: tuple[str, ...]
    risk: str
    run: Callable[[dict[str, Any], PluginContext], PluginResult]
    # Optional verify(params, ctx, result) -> bool, run after the skill.
    verify: Callable[[dict[str, Any], PluginContext, PluginResult], bool] | None = None
    idempotent: bool = False


def skill(
    *,
    ability_id: str,
    name: str,
    description: str,
    triggers: list[str] | tuple[str, ...] = (),
    parameters: dict[str, Any] | None = None,
    permissions: list[str] | tuple[str, ...] = (),
    risk: str = "safe",
    verify: Callable[[dict[str, Any], PluginContext, PluginResult], bool] | None = None,
    idempotent: bool = False,
):
    """Tag a function in a plugin's skills.py with its Sunday skill metadata."""
    if not isinstance(ability_id, str) or not ability_id.strip():
        raise ValueError("ability_id must be a non-empty string such as '0007'.")
    schema = parameters or {
        "type": "object",
        "properties": {},
        "required": [],
        "additionalProperties": False,
    }

    def decorator(func: Callable[[dict[str, Any], PluginContext], PluginResult]):
        spec = SkillSpec(
            ability_id=ability_id.strip(),
            name=name.strip(),
            description=description.strip(),
            triggers=tuple(triggers),
            parameters=schema,
            permissions=tuple(permissions),
            risk=risk,
            run=func,
            verify=verify,
            idempotent=idempotent,
        )
        func.__skill_spec__ = spec
        return func

    return decorator


def collect_skills(module_or_items: Any) -> dict[str, SkillSpec]:
    """Collect SkillSpec objects from a skills module or iterable of functions."""
    items = (
        vars(module_or_items).values()
        if hasattr(module_or_items, "__dict__") and not isinstance(module_or_items, (list, tuple, set, dict))
        else module_or_items
    )
    skills: dict[str, SkillSpec] = {}
    for item in items:
        spec = getattr(item, "__skill_spec__", None)
        if isinstance(spec, SkillSpec):
            if spec.name in skills:
                raise ValueError(f"Duplicate skill name: {spec.name}")
            skills[spec.name] = spec
    return skills


class SkillPlugin(Plugin):
    """Base Plugin implementation backed by tagged functions in skills.py."""

    skills_module: Any = None

    def setup(self, context: PluginContext) -> None:
        super().setup(context)
        self.skills = collect_skills(self.skills_module) if self.skills_module is not None else {}

    def health_check(self) -> PluginHealth:
        return PluginHealth("ok")

    def handle(self, tool_name: str, arguments: dict[str, Any]) -> PluginResult:
        spec = self.skills.get(tool_name)
        if spec is None:
            raise ToolError(f"Unknown tool: {tool_name}")
        for permission in spec.permissions:
            self.context.require_permission(permission)
        return spec.run(dict(arguments or {}), self.context)

    @property
    def VERIFIED_TOOLS(self) -> tuple[str, ...]:  # noqa: N802 - loader contract
        return tuple(name for name, spec in getattr(self, "skills", {}).items() if spec.verify)

    @property
    def IDEMPOTENT_TOOLS(self) -> tuple[str, ...]:  # noqa: N802 - loader contract
        return tuple(name for name, spec in getattr(self, "skills", {}).items() if spec.idempotent)

    def verify(self, tool_name: str, arguments: dict[str, Any], result: PluginResult):
        spec = self.skills.get(tool_name)
        if spec is None or spec.verify is None:
            return None
        if not result.ok:
            return False
        return bool(spec.verify(dict(arguments or {}), self.context, result))
