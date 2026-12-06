from dataclasses import dataclass
from typing import Any, Callable


class ToolError(ValueError):
    pass


@dataclass(frozen=True)
class ToolSpec:
    name: str
    description: str
    parameters: dict[str, Any]
    run: Callable[..., str]
    requires_confirmation: bool = False


class ToolRegistry:
    def __init__(self):
        self._tools: dict[str, ToolSpec] = {}

    def register(self, tool: ToolSpec) -> None:
        if tool.name in self._tools:
            raise ToolError(f"Tool already registered: {tool.name}")
        self._tools[tool.name] = tool

    def get(self, name: str) -> ToolSpec | None:
        return self._tools.get(name)

    def definitions(self) -> list[dict[str, Any]]:
        return [
            {
                "name": tool.name,
                "description": tool.description,
                "parameters": tool.parameters,
            }
            for tool in self._tools.values()
        ]

    def run(self, name: str, arguments: Any) -> str:
        tool = self.get(name)
        if tool is None:
            raise ToolError(f"Unknown tool: {name}")
        validated = validate_arguments(tool.parameters, arguments)
        return tool.run(**validated)


def validate_arguments(schema: dict[str, Any], arguments: Any) -> dict[str, Any]:
    if not isinstance(arguments, dict):
        raise ToolError("Tool arguments must be a JSON object.")

    properties = schema.get("properties", {})
    required = schema.get("required", [])
    additional = schema.get("additionalProperties", False)
    missing = [key for key in required if key not in arguments]
    extra = [key for key in arguments if key not in properties]
    if missing:
        raise ToolError(f"Missing required argument(s): {', '.join(missing)}")
    if extra and not additional:
        raise ToolError(f"Unexpected argument(s): {', '.join(extra)}")

    validated = {}
    for key, value in arguments.items():
        spec = properties[key]
        expected = spec.get("type")
        if expected == "string" and not isinstance(value, str):
            raise ToolError(f"Argument {key} must be a string.")
        if expected == "integer" and (not isinstance(value, int) or isinstance(value, bool)):
            raise ToolError(f"Argument {key} must be an integer.")
        if expected == "number" and (
            not isinstance(value, (int, float)) or isinstance(value, bool)
        ):
            raise ToolError(f"Argument {key} must be a number.")
        if expected == "boolean" and not isinstance(value, bool):
            raise ToolError(f"Argument {key} must be a boolean.")
        if expected == "array" and not isinstance(value, list):
            raise ToolError(f"Argument {key} must be an array.")
        if expected == "object" and not isinstance(value, dict):
            raise ToolError(f"Argument {key} must be an object.")
        if "enum" in spec and value not in spec["enum"]:
            raise ToolError(f"Argument {key} is not an allowed value.")
        if isinstance(value, (int, float)) and not isinstance(value, bool):
            if value < spec.get("minimum", value) or value > spec.get("maximum", value):
                raise ToolError(f"Argument {key} is outside the allowed range.")
        if isinstance(value, str):
            if len(value) > spec.get("maxLength", 2000):
                raise ToolError(f"Argument {key} is too long.")
            if spec.get("minLength", 0) > len(value):
                raise ToolError(f"Argument {key} is too short.")
        validated[key] = value
    return validated


def build_registry(*registrars: Callable[[ToolRegistry], None]) -> ToolRegistry:
    registry = ToolRegistry()
    for register in registrars:
        register(registry)
    return registry


def parse_intent(response_text: str, registry: ToolRegistry) -> tuple[str | None, dict[str, Any]]:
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
    tool = registry.get(intent["tool"])
    if tool is None:
        raise ToolError("Tool intent selected an unregistered tool.")
    return tool.name, validate_arguments(tool.parameters, intent["arguments"])
