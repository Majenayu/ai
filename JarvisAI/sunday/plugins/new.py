"""Create a plugin package from Sunday's working example template."""

import argparse
import json
from pathlib import Path
import re
import shutil

from .catalog import parse_catalog


BASE_DIR = Path(__file__).resolve().parents[2]
PLUGIN_ID_RE = re.compile(r"^[a-z][a-z0-9_-]{1,63}$")


def create_plugin(
    plugin_id: str,
    list_ids: list[int],
    base_dir: str | Path = BASE_DIR,
    agent: str | None = None,
) -> Path:
    """Copy the template, assigning a validated ID and catalog section."""
    if not PLUGIN_ID_RE.fullmatch(plugin_id):
        raise ValueError("Plugin ID must be lowercase kebab/snake case.")
    if not list_ids or len(set(list_ids)) != len(list_ids):
        raise ValueError("Provide one or more unique capability IDs.")
    root = Path(base_dir).resolve()
    catalog = parse_catalog(root / "list.txt")
    by_id = {item.id: item for item in catalog}
    unknown = [item_id for item_id in list_ids if item_id not in by_id]
    if unknown:
        raise ValueError("Unknown capability ID(s): " + ", ".join(map(str, unknown)))
    sections = {by_id[item_id].section for item_id in list_ids}
    if len(sections) != 1:
        raise ValueError("One plugin must cover capability IDs from a single section.")
    if agent is not None:
        from sunday.agents import AGENT_ID_RE, load_agents

        agents, _errors = load_agents(root / "agents")
        if not AGENT_ID_RE.fullmatch(agent) or agent not in agents:
            raise ValueError(f"Unknown agent: {agent}")

    target = root / "plugins" / plugin_id
    if target.exists():
        raise FileExistsError(f"Plugin directory already exists: {target}")
    shutil.copytree(root / "plugins" / "_template", target)
    manifest_path = target / "plugin.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    manifest.update({
        "id": plugin_id,
        "name": plugin_id.replace("-", " ").replace("_", " ").title(),
        "category": sections.pop(),
        "list_ids": list_ids,
    })
    if agent is not None:
        manifest["agent"] = agent
    manifest_path.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    return target


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Create a Sunday power plugin.")
    parser.add_argument("plugin_id")
    parser.add_argument("--list-ids", required=True, help="Comma-separated catalog IDs.")
    parser.add_argument("--agent", help="Agent ID that owns this plugin.")
    args = parser.parse_args(argv)
    try:
        list_ids = [int(value.strip()) for value in args.list_ids.split(",")]
        path = create_plugin(args.plugin_id, list_ids, agent=args.agent)
    except (ValueError, OSError, json.JSONDecodeError) as error:
        parser.error(str(error))
    print(f"Created plugin scaffold: {path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
