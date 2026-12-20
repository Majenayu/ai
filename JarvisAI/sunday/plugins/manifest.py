"""Manifest parsing and validation for Sunday plugins."""

from dataclasses import dataclass
import re
from typing import Any, Mapping


PLUGIN_ID_RE = re.compile(r"^[a-z][a-z0-9_-]{1,63}$")
RISK_LEVELS = {"safe", "confirm", "dangerous"}
SETTING_TYPES = {"string", "integer", "number", "boolean"}
PERMISSIONS = {
    "system", "files", "network", "mic", "camera", "email", "location",
    "calendar", "notifications", "media", "browser",
}


def _validate_object_schema(schema: dict[str, Any], label: str) -> None:
    if schema.get("type") != "object":
        raise ValueError(f"{label} must have type object.")
    properties = schema.get("properties", {})
    required = schema.get("required", [])
    additional = schema.get("additionalProperties", False)
    if not isinstance(properties, dict):
        raise ValueError(f"{label}.properties must be an object.")
    if (
        not isinstance(required, list)
        or not all(isinstance(item, str) for item in required)
        or len(set(required)) != len(required)
        or set(required) - properties.keys()
    ):
        raise ValueError(f"{label}.required must name unique declared properties.")
    if not isinstance(additional, (bool, dict)):
        raise ValueError(f"{label}.additionalProperties must be a boolean or schema.")
    for key, value in properties.items():
        if not isinstance(key, str) or not key:
            raise ValueError(f"{label} property names must be non-empty strings.")
        _validate_value_schema(value, f"{label}.{key}")


def _validate_value_schema(schema: Any, label: str) -> None:
    supported = {"string", "integer", "number", "boolean", "object", "array"}
    if not isinstance(schema, dict) or schema.get("type") not in supported:
        raise ValueError(f"{label} must declare a supported JSON schema type.")
    if "enum" in schema and (
        not isinstance(schema["enum"], list) or not schema["enum"]
    ):
        raise ValueError(f"{label}.enum must be a non-empty array.")
    for bound in (
        "minimum", "maximum", "minLength", "maxLength", "minItems", "maxItems"
    ):
        if bound in schema and (
            isinstance(schema[bound], bool)
            or not isinstance(schema[bound], (int, float))
        ):
            raise ValueError(f"{label}.{bound} must be a number.")
    if schema.get("type") == "object":
        _validate_object_schema(schema, label)
    elif schema.get("type") == "array":
        if "items" not in schema:
            raise ValueError(f"{label}.items is required for array schemas.")
        _validate_value_schema(schema["items"], f"{label}.items")


@dataclass(frozen=True)
class ToolManifest:
    name: str
    description: str
    parameters: dict[str, Any]
    risk: str
    permissions: tuple[str, ...] = ()
    examples: tuple[str, ...] = ()
    agent: str | None = None
    confirm_text: str | None = None


@dataclass(frozen=True)
class PluginManifest:
    id: str
    name: str
    version: str
    description: str
    author: str
    category: str
    list_ids: tuple[int, ...]
    tools: tuple[ToolManifest, ...]
    permissions: tuple[str, ...]
    requires: dict[str, Any]
    settings: tuple[dict[str, Any], ...]
    examples: tuple[str, ...]
    icon: str = "◈"
    agent: str | None = None
    panels: tuple[dict[str, Any], ...] = ()

    @classmethod
    def from_mapping(
        cls, value: Mapping[str, Any], categories: set[str] | None = None
    ) -> "PluginManifest":
        if not isinstance(value, Mapping):
            raise ValueError("Plugin manifest must be a JSON object.")
        required_fields = {
            "id", "name", "version", "description", "author", "category",
            "list_ids", "tools", "permissions", "requires", "settings",
            "examples",
        }
        missing = sorted(required_fields - set(value))
        if missing:
            raise ValueError(f"Missing manifest field(s): {', '.join(missing)}.")
        plugin_id = _string(value["id"], "id")
        if not PLUGIN_ID_RE.fullmatch(plugin_id):
            raise ValueError("Plugin id must be lowercase kebab/snake case.")
        category = _string(value["category"], "category")
        if categories is not None and category not in categories:
            raise ValueError(f"Unknown capability category: {category}.")
        list_ids = value["list_ids"]
        if not isinstance(list_ids, list) or not list_ids:
            raise ValueError("list_ids must be a non-empty array.")
        parsed_ids = tuple(_list_id(item) for item in list_ids)
        if len(set(parsed_ids)) != len(parsed_ids):
            raise ValueError("list_ids must not contain duplicates.")
        raw_tools = value["tools"]
        if not isinstance(raw_tools, list) or not raw_tools:
            raise ValueError("tools must be a non-empty array.")
        tools = tuple(_parse_tool(tool) for tool in raw_tools)
        names = [tool.name for tool in tools]
        if len(set(names)) != len(names):
            raise ValueError("Tool names must be unique within a plugin.")
        permissions = _string_list(value["permissions"], "permissions")
        unknown_permissions = set(permissions) - PERMISSIONS
        if unknown_permissions:
            raise ValueError(
                "Unknown permission(s): " + ", ".join(sorted(unknown_permissions))
            )
        for tool in tools:
            undeclared = set(tool.permissions) - set(permissions)
            if undeclared:
                raise ValueError(
                    f"Tool {tool.name} uses undeclared permission(s): "
                    + ", ".join(sorted(undeclared))
                )
        requires = value["requires"]
        if not isinstance(requires, dict):
            raise ValueError("requires must be an object.")
        for key in ("pip", "env", "os"):
            if key in requires:
                requires[key] = _string_list(requires[key], f"requires.{key}")
        settings = value["settings"]
        if not isinstance(settings, list):
            raise ValueError("settings must be an array.")
        parsed_settings = tuple(_parse_setting(item) for item in settings)
        setting_keys = [setting["key"] for setting in parsed_settings]
        if len(set(setting_keys)) != len(setting_keys):
            raise ValueError("Plugin setting keys must be unique.")
        examples = _string_list(value["examples"], "examples")
        panels = value.get("panels", [])
        if not isinstance(panels, list):
            raise ValueError("panels must be an array.")
        parsed_panels = tuple(_parse_panel(item) for item in panels)
        return cls(
            id=plugin_id,
            name=_string(value["name"], "name"),
            version=_string(value["version"], "version"),
            description=_string(value["description"], "description"),
            author=_string(value["author"], "author"),
            category=category,
            list_ids=parsed_ids,
            tools=tools,
            permissions=tuple(permissions),
            requires=dict(requires),
            settings=parsed_settings,
            examples=tuple(examples),
            icon=_string(value.get("icon", "◈"), "icon"),
            agent=_optional_agent(value.get("agent"), "agent"),
            panels=parsed_panels,
        )


def _string(value: Any, label: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{label} must be a non-empty string.")
    return value.strip()


def _string_list(value: Any, label: str) -> list[str]:
    if not isinstance(value, list) or not all(
        isinstance(item, str) and item.strip() for item in value
    ):
        raise ValueError(f"{label} must be an array of non-empty strings.")
    return [item.strip() for item in value]


def _list_id(value: Any) -> int:
    if not isinstance(value, int) or isinstance(value, bool):
        raise ValueError("Capability IDs must be integers from 1 to 1000.")
    item = value
    if not 1 <= item <= 1000:
        raise ValueError("Capability IDs must be integers from 1 to 1000.")
    return item


def _parse_tool(value: Any) -> ToolManifest:
    if not isinstance(value, dict):
        raise ValueError("Every tool declaration must be an object.")
    name = _string(value.get("name"), "tool.name")
    description = _string(value.get("description"), f"tool {name} description")
    parameters = value.get("parameters")
    if not isinstance(parameters, dict):
        raise ValueError(f"Tool {name} parameters must be an object JSON schema.")
    _validate_object_schema(parameters, f"Tool {name} parameters")
    risk = _string(value.get("risk"), f"tool {name} risk")
    if risk not in RISK_LEVELS:
        raise ValueError(f"Tool {name} risk must be one of {sorted(RISK_LEVELS)}.")
    permissions = _string_list(value.get("permissions", []), f"tool {name} permissions")
    examples = _string_list(value.get("examples", []), f"tool {name} examples")
    confirm_text = value.get("confirm_text")
    if confirm_text is not None and not isinstance(confirm_text, str):
        raise ValueError(f"Tool {name} confirm_text must be a string.")
    return ToolManifest(
        name, description, dict(parameters), risk, tuple(permissions),
        tuple(examples), _optional_agent(value.get("agent"), f"tool {name} agent"),
        confirm_text,
    )


def _parse_panel(value: Any) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise ValueError("Every panel declaration must be an object.")
    panel_id = _string(value.get("id"), "panel.id")
    title = _string(value.get("title"), f"panel {panel_id} title")
    panel_type = _string(value.get("type"), f"panel {panel_id} type")
    supported = {
        "list", "detail", "form", "map", "stat", "chart", "timer",
        "editor", "gallery", "timeline",
    }
    if panel_type not in supported:
        raise ValueError(
            f"Panel {panel_id} type must be one of {sorted(supported)}."
        )
    size = value.get("size", "m")
    if size not in {"s", "m", "l"}:
        raise ValueError(f"Panel {panel_id} size must be s, m, or l.")
    data_tool = value.get("data_tool")
    data_endpoint = value.get("data_endpoint")
    if data_tool is not None:
        data_tool = _string(data_tool, f"panel {panel_id} data_tool")
    if data_endpoint is not None:
        data_endpoint = _string(data_endpoint, f"panel {panel_id} data_endpoint")
    refresh_seconds = value.get("refresh_seconds", 0)
    if (
        isinstance(refresh_seconds, bool)
        or not isinstance(refresh_seconds, int)
        or refresh_seconds < 0
    ):
        raise ValueError(f"Panel {panel_id} refresh_seconds must be a non-negative integer.")
    actions = value.get("actions", [])
    if not isinstance(actions, list):
        raise ValueError(f"Panel {panel_id} actions must be an array.")
    parsed_actions = []
    for action in actions:
        if not isinstance(action, dict):
            raise ValueError(f"Panel {panel_id} actions must contain objects.")
        label = _string(action.get("label"), f"panel {panel_id} action label")
        tool = _string(action.get("tool"), f"panel {panel_id} action tool")
        risk = action.get("risk", "safe")
        if risk not in RISK_LEVELS:
            raise ValueError(f"Panel {panel_id} action risk must be safe, confirm, or dangerous.")
        action_entry: dict[str, Any] = {"label": label, "tool": tool, "risk": risk}
        raw_args = action.get("arguments")
        if raw_args is not None:
            if not isinstance(raw_args, dict):
                raise ValueError(f"Panel {panel_id} action arguments must be an object.")
            action_entry["arguments"] = dict(raw_args)
        parsed_actions.append(action_entry)
    return {
        "id": panel_id,
        "title": title,
        "type": panel_type,
        "size": size,
        "data_tool": data_tool,
        "data_endpoint": data_endpoint,
        "refresh_seconds": refresh_seconds,
        "actions": parsed_actions,
    }


def _optional_agent(value: Any, label: str) -> str | None:
    if value is None:
        return None
    agent_id = _string(value, label)
    if not re.fullmatch(r"[a-z][a-z0-9_-]{1,63}", agent_id):
        raise ValueError(f"{label} must be a lowercase agent ID.")
    return agent_id


def _parse_setting(value: Any) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise ValueError("Every plugin setting must be an object.")
    key = _string(value.get("key"), "setting.key")
    setting_type = _string(value.get("type"), f"setting {key} type")
    if setting_type not in SETTING_TYPES:
        raise ValueError(f"Setting {key} has unsupported type {setting_type}.")
    _string(value.get("label"), f"setting {key} label")
    if "default" not in value:
        raise ValueError(f"Setting {key} is missing its default value.")
    default = value["default"]
    expected = {
        "string": str,
        "integer": int,
        "number": (int, float),
        "boolean": bool,
    }[setting_type]
    if isinstance(default, bool) and setting_type in {"integer", "number"}:
        raise ValueError(f"Setting {key} default has the wrong type.")
    if not isinstance(default, expected):
        raise ValueError(f"Setting {key} default has the wrong type.")
    return {
        "key": key,
        "type": setting_type,
        "default": default,
        "label": value["label"].strip(),
    }


def validate_manifest(
    value: Mapping[str, Any], categories: set[str] | None = None
) -> PluginManifest:
    return PluginManifest.from_mapping(value, categories)
