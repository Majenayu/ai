"""Print capability coverage and installed plugin mappings."""

from pathlib import Path

from .loader import PluginManager


BASE_DIR = Path(__file__).resolve().parents[2]


def main() -> int:
    manager = PluginManager(BASE_DIR, start_scheduler=False)
    try:
        catalog = manager.catalog()
        coverage = catalog["coverage"]
        print(
            f"Covered capabilities: {coverage['covered']} / {coverage['total']} "
            f"({coverage['enabled']} enabled)"
        )
        print("By section:")
        for section, counts in sorted(coverage["sections"].items()):
            print(
                f"  {section}: {counts['covered']} covered, "
                f"{counts['enabled']} enabled / {counts['total']} total"
            )
        print("Plugin coverage:")
        for plugin in manager.snapshot()["plugins"]:
            manifest = plugin["manifest"]
            state = "enabled" if plugin["enabled"] and plugin["health"]["status"] == "ok" else plugin["health"]["status"]
            print(
                f"  {manifest['id']} ({state}): "
                f"{', '.join(manifest['list_ids'])}"
            )
        for plugin_id, message in sorted(manager.load_errors.items()):
            print(f"  {plugin_id} (error): {message}")
    finally:
        manager.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
