"""Data-driven specialist-agent definitions and ownership helpers."""

import json
from pathlib import Path
import re
from typing import Any


AGENT_ID_RE = re.compile(r"^[a-z][a-z0-9_-]{1,63}$")
REQUIRED_FIELDS = {
    "id", "name", "role", "persona", "color", "icon", "voice",
    "model_preference", "sections", "plugins", "enabled", "greeting",
}


def validate_agent(value: Any, expected_id: str | None = None) -> dict:
    """Validate and normalize an agent JSON document."""
    if not isinstance(value, dict):
        raise ValueError("Agent manifest must be a JSON object.")
    missing = REQUIRED_FIELDS - value.keys()
    if missing:
        raise ValueError("Missing agent field(s): " + ", ".join(sorted(missing)))
    agent_id = value["id"]
    if not isinstance(agent_id, str) or not AGENT_ID_RE.fullmatch(agent_id):
        raise ValueError("Agent id must be lowercase kebab/snake case.")
    if expected_id and agent_id != expected_id:
        raise ValueError(f"Agent id {agent_id!r} does not match directory {expected_id!r}.")
    for key in ("name", "role", "persona", "icon", "greeting"):
        if not isinstance(value[key], str) or not value[key].strip():
            raise ValueError(f"Agent {key} must be a non-empty string.")
    color = value["color"]
    if not isinstance(color, str) or not re.fullmatch(r"#[0-9a-fA-F]{6}", color):
        raise ValueError("Agent color must be a six-digit hex color.")
    if not isinstance(value["enabled"], bool):
        raise ValueError("Agent enabled must be boolean.")
    for key in ("sections", "plugins", "model_preference"):
        if not isinstance(value[key], list) or not all(
            isinstance(item, str) and item.strip() for item in value[key]
        ):
            raise ValueError(f"Agent {key} must be an array of non-empty strings.")
    voice = value["voice"]
    if not isinstance(voice, dict):
        raise ValueError("Agent voice must be an object.")
    provider = voice.get("provider", "sapi")
    voice_id = voice.get("id", "")
    speed = voice.get("speed", 160)
    if provider not in {"sapi", "piper"}:
        raise ValueError("Agent voice provider must be sapi or piper.")
    if not isinstance(voice_id, str):
        raise ValueError("Agent voice id must be a string.")
    if not isinstance(speed, int) or isinstance(speed, bool) or not 80 <= speed <= 300:
        raise ValueError("Agent voice speed must be from 80 to 300.")
    length_scale = voice.get("length_scale")
    pitch = voice.get("pitch")
    noise_scale = voice.get("noise_scale")
    if length_scale is not None and (
        not isinstance(length_scale, (int, float))
        or isinstance(length_scale, bool)
        or not 0.5 <= float(length_scale) <= 2.0
    ):
        raise ValueError("Agent voice length_scale must be from 0.5 to 2.0.")
    if pitch is not None and (
        not isinstance(pitch, (int, float))
        or isinstance(pitch, bool)
        or not -1.0 <= float(pitch) <= 1.0
    ):
        raise ValueError("Agent voice pitch must be from -1.0 to 1.0.")
    if noise_scale is not None and (
        not isinstance(noise_scale, (int, float))
        or isinstance(noise_scale, bool)
        or not 0.0 <= float(noise_scale) <= 1.0
    ):
        raise ValueError("Agent voice noise_scale must be from 0.0 to 1.0.")
    normalized = dict(value)
    normalized_voice = {"provider": provider, "id": voice_id, "speed": speed}
    for key in ("length_scale", "pitch", "noise_scale"):
        if key in voice:
            normalized_voice[key] = voice[key]
    normalized["voice"] = normalized_voice
    normalized["list_ids"] = _optional_ids(value.get("list_ids", []), "list_ids")
    normalized["exclude_list_ids"] = _optional_ids(
        value.get("exclude_list_ids", []), "exclude_list_ids"
    )
    # Phase 6: optional tool allowlist, permission scope, and execution limits.
    # Absent means "not yet scoped" (legacy behaviour); present means enforced
    # by the engine/policy layer. Sunday (main) may declare ["*"].
    allowlist = value.get("tool_allowlist", [])
    if not isinstance(allowlist, list) or not all(
        isinstance(item, str) and item.strip() for item in allowlist
    ):
        raise ValueError("Agent tool_allowlist must be an array of non-empty strings.")
    normalized["tool_allowlist"] = list(dict.fromkeys(allowlist))
    scope = value.get("scope", {})
    if not isinstance(scope, dict):
        raise ValueError("Agent scope must be an object.")
    permissions = scope.get("permissions", [])
    if not isinstance(permissions, list) or not all(
        isinstance(item, str) and item.strip() for item in permissions
    ):
        raise ValueError("Agent scope.permissions must be an array of non-empty strings.")
    normalized["scope"] = {"permissions": list(dict.fromkeys(permissions))}
    limits = value.get("limits", {})
    if not isinstance(limits, dict):
        raise ValueError("Agent limits must be an object.")
    clean_limits = {}
    for key, lo, hi in (("max_steps", 1, 50), ("max_tool_calls", 1, 100),
                        ("timeout_seconds", 1, 3600)):
        if key in limits:
            val = limits[key]
            if not isinstance(val, int) or isinstance(val, bool) or not lo <= val <= hi:
                raise ValueError(f"Agent limits.{key} must be an integer from {lo} to {hi}.")
            clean_limits[key] = val
    normalized["limits"] = clean_limits
    return normalized


def agent_can_use_tool(agent: dict, tool_name: str, permissions=()) -> tuple[bool, str]:
    """Phase 6 enforcement helper: allowlist + scope check for one tool call."""
    allowlist = agent.get("tool_allowlist") or []
    if allowlist and "*" not in allowlist and tool_name not in allowlist:
        return False, f"Agent {agent.get('id')} is not allowlisted for tool {tool_name}."
    scoped = (agent.get("scope") or {}).get("permissions") or []
    if scoped and "*" not in scoped:
        missing = [perm for perm in permissions if perm not in scoped]
        if missing:
            return False, f"Agent {agent.get('id')} scope lacks permission(s): {', '.join(missing)}."
    return True, ""


def _optional_ids(value: Any, key: str) -> list[int]:
    if not isinstance(value, list) or not all(
        isinstance(item, int) and not isinstance(item, bool) and 1 <= item <= 1000
        for item in value
    ):
        raise ValueError(f"Agent {key} must contain catalog IDs from 1 to 1000.")
    if len(set(value)) != len(value):
        raise ValueError(f"Agent {key} must not contain duplicates.")
    return value


def load_agents(directory: str | Path) -> tuple[dict[str, dict], dict[str, str]]:
    """Load valid agent manifests; report malformed entries without hiding others."""
    root = Path(directory)
    agents = {}
    errors = {}
    if not root.is_dir():
        return agents, errors
    for agent_dir in sorted(root.iterdir()):
        if not agent_dir.is_dir() or agent_dir.name.startswith("_"):
            continue
        path = agent_dir / "agent.json"
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
            agent = validate_agent(data, agent_dir.name)
            agents[agent["id"]] = agent
        except (OSError, json.JSONDecodeError, ValueError) as error:
            errors[agent_dir.name] = str(error)
    return agents, errors


def infer_agent_id(
    plugin_id: str,
    category: str,
    agents: dict[str, dict],
    explicit: str | None = None,
) -> str:
    """Resolve explicit plugin ownership, then declared sections, then Sunday."""
    if explicit and explicit in agents:
        return explicit
    for agent_id, agent in agents.items():
        if plugin_id in agent.get("plugins", []):
            return agent_id
    for agent_id, agent in agents.items():
        if category in agent.get("sections", []):
            return agent_id
    return "sunday"


def owner_for_capability(item: dict, agents: dict[str, dict]) -> str:
    """Resolve catalog ownership, honoring explicit cross-section assignments."""
    item_id = int(item["id"])
    for agent_id, agent in agents.items():
        if item_id in agent.get("list_ids", []):
            return agent_id
    for agent_id, agent in agents.items():
        if item_id in agent.get("exclude_list_ids", []):
            continue
        if item.get("agent_id") == agent_id:
            return agent_id
        if item.get("plugin_id") in agent.get("plugins", []):
            return agent_id
        if item["section"] in agent.get("sections", []):
            return agent_id
    return "sunday"
