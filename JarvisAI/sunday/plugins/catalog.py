"""Parser and status projection for the human-maintained capability catalog."""

from dataclasses import dataclass
from pathlib import Path
import re
from typing import Iterable


SECTION_RE = re.compile(r"^===\s*\d+\.\s*(.*?)\s*===$")
ITEM_RE = re.compile(r"^(\d{4})\s*\|\s*([^|]+?)\s*\|\s*(.+?)\s*$")


@dataclass(frozen=True)
class Capability:
    id: int
    title: str
    description: str
    section: str
    status: str = "planned"
    plugin_id: str | None = None
    health: str | None = None

    @property
    def id_text(self) -> str:
        return f"{self.id:04d}"

    def to_dict(self) -> dict:
        return {
            "id": self.id_text,
            "number": self.id,
            "title": self.title,
            "description": self.description,
            "section": self.section,
            "status": self.status,
            "plugin_id": self.plugin_id,
            "health": self.health,
        }


def parse_catalog(path: str | Path, *, expected_count: int | None = 1000) -> list[Capability]:
    """Parse list.txt and reject malformed, duplicate, or sectionless entries."""
    catalog_path = Path(path)
    if not catalog_path.is_file():
        raise FileNotFoundError(f"Capability catalog does not exist: {catalog_path}")
    section = None
    items = []
    seen = set()
    errors = []
    for line_number, raw_line in enumerate(
        catalog_path.read_text(encoding="utf-8").splitlines(), start=1
    ):
        line = raw_line.strip()
        if not line:
            continue
        section_match = SECTION_RE.fullmatch(line)
        if section_match:
            section = section_match.group(1).strip()
            continue
        item_match = ITEM_RE.fullmatch(line)
        if item_match:
            item_id = int(item_match.group(1))
            if section is None:
                errors.append(f"line {line_number}: item has no section")
                continue
            if item_id in seen:
                errors.append(f"line {line_number}: duplicate capability {item_id:04d}")
                continue
            seen.add(item_id)
            items.append(Capability(
                item_id,
                item_match.group(2).strip(),
                item_match.group(3).strip(),
                section,
            ))
    if expected_count is not None and len(items) != expected_count:
        errors.append(f"expected {expected_count} items, found {len(items)}")
    if errors:
        raise ValueError("Invalid capability catalog: " + "; ".join(errors[:12]))
    if any(item.id != index for index, item in enumerate(sorted(items, key=lambda x: x.id), 1)):
        raise ValueError("Capability numbers must be continuous from 0001.")
    return sorted(items, key=lambda item: item.id)


def project_status(
    items: Iterable[Capability],
    plugins: Iterable[dict],
    errors: dict[str, str] | None = None,
) -> list[Capability]:
    """Apply plugin coverage and health to catalog capabilities."""
    coverage = {}
    error_map = errors or {}
    for plugin in plugins:
        manifest = plugin.get("manifest", {})
        plugin_id = manifest.get("id")
        if not plugin_id:
            continue
        for item_id in manifest.get("list_ids", []):
            coverage[int(item_id)] = plugin
    result = []
    for item in items:
        plugin = coverage.get(item.id)
        if plugin is None:
            result.append(item)
            continue
        manifest = plugin["manifest"]
        health = plugin.get("health", {})
        if plugin_id_error := error_map.get(manifest["id"]):
            status = "error"
            message = plugin_id_error
        elif health.get("status", "ok") != "ok":
            status = "error"
            message = health.get("message", "Plugin health check failed.")
        elif not plugin.get("enabled", True) or not plugin.get("agent_enabled", True):
            status = "disabled"
            message = None
        else:
            status = "enabled"
            message = None
        result.append(Capability(
            id=item.id,
            title=item.title,
            description=item.description,
            section=item.section,
            status=status,
            plugin_id=manifest["id"],
            health=message,
        ))
    return result
