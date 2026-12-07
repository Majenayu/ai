"""Validated tool schemas and the core-enforced plugin execution registry."""

from dataclasses import dataclass
from datetime import datetime, timezone
import math
import time
from typing import Any, Callable

from .base import PluginResult


class ToolError(ValueError):
    """A user-safe tool validation or execution error."""


@dataclass(frozen=True)
class ToolSpec:
    name: str
    description: str
    parameters: dict[str, Any]
    run: Callable[..., Any]
    requires_confirmation: bool = False
    risk: str = "safe"
    permissions: tuple[str, ...] = ()
    plugin_id: str = "legacy"
    category: str = "Other"
    enabled: bool = True
    examples: tuple[str, ...] = ()
    agent_id: str = "sunday"


class PluginRegistry:
    """Single source of truth for enabled plugin tools and their permissions."""

    def __init__(
        self,
        *,
        enforce_confirmations: bool = True,
        kill_switch: bool = False,
        activity_callback: Callable[[dict[str, Any]], None] | None = None,
    ):
        self._tools: dict[str, ToolSpec] = {}
        self.enforce_confirmations = enforce_confirmations
        self.kill_switch = kill_switch
        self.activity: list[dict[str, Any]] = []
        self.activity_callback = activity_callback

    def register(self, tool: ToolSpec) -> None:
        if tool.name in self._tools:
            raise ToolError(f"Tool already registered: {tool.name}")
        if tool.risk not in {"safe", "confirm", "dangerous"}:
            raise ToolError(f"Unsupported risk level for tool {tool.name}.")
        self._tools[tool.name] = tool

    def get(self, name: str) -> ToolSpec | None:
        return self._tools.get(name)

    def definitions(self) -> list[dict[str, Any]]:
        if self.kill_switch:
            return []
        return [
            {
                "name": tool.name,
                "description": tool.description,
                "parameters": tool.parameters,
            }
            for tool in self._tools.values()
            if tool.enabled
        ]

    def details(self) -> list[dict[str, Any]]:
        return [
            {
                "name": tool.name,
                "description": tool.description,
                "parameters": tool.parameters,
                "risk": tool.risk,
                "permissions": list(tool.permissions),
                "plugin_id": tool.plugin_id,
                "agent_id": tool.agent_id,
                "category": tool.category,
                "enabled": tool.enabled and not self.kill_switch,
                "examples": list(tool.examples),
            }
            for tool in self._tools.values()
        ]

    def run(
        self,
        name: str,
        arguments: Any,
        *,
        spoken_confirmation: bool = False,
    ) -> str:
        result = self.execute(name, arguments, spoken_confirmation=spoken_confirmation)
        return result.speech

    def execute(
        self,
        name: str,
        arguments: Any,
        *,
        spoken_confirmation: bool = False,
    ) -> PluginResult:
        tool = self.get(name)
        started = time.monotonic()
        if self.kill_switch:
            raise ToolError("All Sunday powers are disabled by the global kill switch.")
        if tool is None:
            raise ToolError(f"Unknown tool: {name}")
        if not tool.enabled:
            raise ToolError(f"Power {tool.plugin_id} is disabled.")
        if self.enforce_confirmations and (
            tool.requires_confirmation or tool.risk in {"confirm", "dangerous"}
        ):
            if not spoken_confirmation:
                raise ToolError("This action requires a spoken confirmation.")
        validated = validate_arguments(tool.parameters, arguments)
        try:
            raw_result = tool.run(**validated)
            result = _normalize_result(raw_result)
        except Exception as error:
            self._record_activity(
                tool,
                ok=False,
                elapsed=time.monotonic() - started,
                confirmation_used=spoken_confirmation,
                error=str(error),
            )
            raise
        self._record_activity(
            tool,
            ok=result.ok,
            elapsed=time.monotonic() - started,
            confirmation_used=spoken_confirmation,
            error=None if result.ok else result.display,
        )
        return result

    def set_kill_switch(self, disabled: bool) -> None:
        self.kill_switch = bool(disabled)

    def _record_activity(
        self,
        tool: ToolSpec,
        *,
        ok: bool,
        elapsed: float,
        confirmation_used: bool,
        error: str | None,
    ) -> None:
        item = {
            "timestamp": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "plugin_id": tool.plugin_id,
            "agent_id": tool.agent_id,
            "tool": tool.name,
            "ok": ok,
            "result": "success" if ok else "failed",
            "confirmation_used": bool(confirmation_used),
            "duration_ms": round(elapsed * 1000, 1),
        }
        if error:
            item["error"] = "Tool execution failed."
        self.activity.append(item)
        del self.activity[:-200]
        if self.activity_callback is not None:
            self.activity_callback(dict(item))


def _normalize_result(value: Any) -> PluginResult:
    if isinstance(value, PluginResult):
        return value
    if isinstance(value, str):
        return PluginResult(ok=True, speech=value, display=value)
    if isinstance(value, dict):
        if not isinstance(value.get("ok"), bool):
            raise ToolError("Plugin result must include a boolean 'ok' field.")
        speech = value.get("speech", "")
        display = value.get("display", speech)
        data = value.get("data", {})
        if not isinstance(speech, str) or not isinstance(display, str) or not isinstance(data, dict):
            raise ToolError("Plugin result speech, display, or data has an invalid type.")
        return PluginResult(value["ok"], speech, display, data)
    raise ToolError("Plugin handler returned an unsupported result type.")


def validate_arguments(schema: dict[str, Any], arguments: Any) -> dict[str, Any]:
    if not isinstance(arguments, dict):
        raise ToolError("Tool arguments must be a JSON object.")
    _validate_value(schema, arguments, "arguments")
    return arguments


def _validate_value(schema: dict[str, Any], value: Any, path: str) -> None:
    expected = schema.get("type")
    matches = {
        "string": lambda item: isinstance(item, str),
        "integer": lambda item: isinstance(item, int) and not isinstance(item, bool),
        "number": lambda item: isinstance(item, (int, float)) and not isinstance(item, bool),
        "boolean": lambda item: isinstance(item, bool),
        "object": lambda item: isinstance(item, dict),
        "array": lambda item: isinstance(item, list),
    }
    if expected not in matches or not matches[expected](value):
        article = "an" if expected in {"integer", "object", "array"} else "a"
        raise ToolError(f"{path} must be {article} {expected or 'valid'} value.")
    if "enum" in schema and value not in schema["enum"]:
        raise ToolError(f"{path} is not an allowed value.")
    if expected in {"integer", "number"}:
        if not math.isfinite(value):
            raise ToolError(f"{path} must be finite.")
        if value < schema.get("minimum", value) or value > schema.get("maximum", value):
            raise ToolError(f"{path} is outside the allowed range.")
    if expected == "string":
        if len(value) > schema.get("maxLength", 2000):
            raise ToolError(f"{path} is too long.")
        if len(value) < schema.get("minLength", 0):
            raise ToolError(f"{path} is too short.")
    if expected == "array":
        if len(value) > schema.get("maxItems", 1000):
            raise ToolError(f"{path} has too many items.")
        if len(value) < schema.get("minItems", 0):
            raise ToolError(f"{path} has too few items.")
        for index, item in enumerate(value):
            _validate_value(schema["items"], item, f"{path}[{index}]")
    if expected == "object":
        properties = schema.get("properties", {})
        missing = [key for key in schema.get("required", []) if key not in value]
        extra = [key for key in value if key not in properties]
        if missing:
            raise ToolError(f"Missing required argument(s): {', '.join(missing)}")
        additional = schema.get("additionalProperties", False)
        if extra and additional is False:
            raise ToolError(f"Unexpected argument(s): {', '.join(extra)}")
        for key, item in value.items():
            if key in properties:
                _validate_value(properties[key], item, f"{path}.{key}")
            elif isinstance(additional, dict):
                _validate_value(additional, item, f"{path}.{key}")


def parse_intent(response_text: str, registry: PluginRegistry) -> tuple[str | None, dict[str, Any]]:
    import json

    try:
        intent = json.loads(response_text)
    except (TypeError, json.JSONDecodeError):
        raise ToolError("Tool intent was not valid JSON.")
    if (
        not isinstance(intent, dict)
        or set(intent) != {"tool", "arguments"}
        or (intent["tool"] is not None and not isinstance(intent["tool"], str))
    ):
        raise ToolError("Tool intent must contain exactly tool and arguments.")
    if intent["tool"] is None:
        if intent["arguments"] != {}:
            raise ToolError("A no-tool intent must have empty arguments.")
        return None, {}
    if registry.kill_switch:
        raise ToolError("All Sunday powers are disabled by the global kill switch.")
    tool = registry.get(intent["tool"])
    if tool is None or not tool.enabled:
        raise ToolError("Tool intent selected an unavailable or disabled tool.")
    return tool.name, validate_arguments(tool.parameters, intent["arguments"])


def build_registry(*registrars: Callable[[PluginRegistry], None]) -> PluginRegistry:
    registry = PluginRegistry(enforce_confirmations=False)
    for register in registrars:
        register(registry)
    return registry


ToolRegistry = PluginRegistry
