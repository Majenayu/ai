"""Plugin discovery, health checking, enablement, and hot reload."""

import importlib.util
import hashlib
import json
import logging
import os
from pathlib import Path
import re
import sys
import threading
from typing import Any

from sunday.config import SundayConfig
from .base import PluginContext, PluginHealth, PluginResult
from .catalog import parse_catalog, project_status
from .manifest import PluginManifest, validate_manifest
from .registry import PluginRegistry, ToolError, ToolSpec
from .scheduler import JobScheduler


_PACKAGE_NAME_RE = re.compile(
    r"^[A-Za-z_][A-Za-z0-9_]*(?:\.[A-Za-z_][A-Za-z0-9_]*)*$"
)


class PluginManager:
    """Owns loaded plugin instances and rebuilds the active tool registry."""

    def __init__(
        self,
        base_dir: str | Path,
        *,
        plugin_dir: str | Path | None = None,
        context_options: dict[str, Any] | None = None,
        start_scheduler: bool = True,
    ):
        self.base_dir = Path(base_dir).resolve()
        self.config = SundayConfig.load(self.base_dir)
        self.plugin_dir = Path(plugin_dir or self.base_dir / "plugins")
        self.storage_dir = self.base_dir / "plugin_data"
        self.catalog_path = self.base_dir / "list.txt"
        self.context_options = dict(context_options or {})
        self.logger = logging.getLogger("sunday.plugins")
        self._lock = threading.RLock()
        self.plugins: dict[str, dict[str, Any]] = {}
        self.broken_plugins: dict[str, dict[str, Any]] = {}
        self.load_errors: dict[str, str] = {}
        self.registry = PluginRegistry(
            kill_switch=self.config.settings.plugins_killed,
            activity_callback=self._save_activity,
        )
        self.activity_path = self.base_dir / "plugin_activity.json"
        self.registry.activity = self._load_activity()
        self.scheduler = JobScheduler(
            self.base_dir / "scheduled_jobs.json",
            self._execute_scheduled,
            start_worker=start_scheduler,
            logger=self.logger,
        )
        self.reload()

    def _categories(self) -> set[str] | None:
        if not self.catalog_path.is_file():
            return None
        return {item.section for item in parse_catalog(self.catalog_path)}

    def _load_activity(self) -> list[dict]:
        try:
            data = json.loads(self.activity_path.read_text(encoding="utf-8"))
        except FileNotFoundError:
            return []
        except (OSError, json.JSONDecodeError) as error:
            self.logger.warning("Could not read plugin activity: %s", error)
            return []
        return data[-200:] if isinstance(data, list) else []

    def _save_activity(self, entry: dict) -> None:
        with self._lock:
            activity = list(self.registry.activity)
            activity = activity[-200:]
            self.activity_path.parent.mkdir(parents=True, exist_ok=True)
            temporary = self.activity_path.with_suffix(".tmp")
            temporary.write_text(json.dumps(activity, indent=2), encoding="utf-8")
            os.replace(temporary, self.activity_path)

    def _module_for(self, plugin_id: str, package_dir: Path):
        digest = hashlib.sha256(plugin_id.encode("utf-8")).hexdigest()[:16]
        module_name = f"_sunday_plugin_{digest}"
        for name in tuple(sys.modules):
            if name == module_name or name.startswith(module_name + "."):
                del sys.modules[name]
        spec = importlib.util.spec_from_file_location(
            module_name,
            package_dir / "__init__.py",
            submodule_search_locations=[str(package_dir)],
        )
        if spec is None or spec.loader is None:
            raise ImportError(f"Could not load plugin package {plugin_id}.")
        module = importlib.util.module_from_spec(spec)
        sys.modules[module_name] = module
        try:
            spec.loader.exec_module(module)
        except Exception:
            sys.modules.pop(module_name, None)
            raise
        return module

    def _requirements_health(self, manifest: PluginManifest) -> PluginHealth:
        missing_keys = [
            key for key in manifest.requires.get("env", [])
            if not self.config.environ.get(key, "").strip()
        ]
        if missing_keys:
            return PluginHealth(
                "missing_key",
                "Missing environment key(s): " + ", ".join(missing_keys),
            )
        missing_packages = []
        package_imports = {
            "google-api-python-client": "googleapiclient",
            "google-auth-httplib2": "google_auth_httplib2",
            "google-auth-oauthlib": "google_auth_oauthlib",
            "pygetwindow": "pygetwindow",
            "pycaw": "pycaw",
            "pillow": "PIL",
        }
        for package in manifest.requires.get("pip", []):
            import_name = package_imports.get(package.casefold(), package.replace("-", "_"))
            if not _PACKAGE_NAME_RE.fullmatch(import_name):
                raise ValueError(f"Invalid required package name: {package}")
            try:
                available = importlib.util.find_spec(import_name) is not None
            except (ImportError, ModuleNotFoundError, ValueError):
                available = False
            if not available:
                missing_packages.append(package)
        if missing_packages:
            return PluginHealth(
                "missing_package",
                "Missing package(s): " + ", ".join(missing_packages),
            )
        required_os = {item.casefold() for item in manifest.requires.get("os", [])}
        current_os = {
            "nt": "windows",
            "posix": "linux" if sys.platform.startswith("linux") else sys.platform,
        }.get(os.name, os.name)
        if required_os and current_os.casefold() not in required_os:
            return PluginHealth(
                "error",
                f"Requires OS: {', '.join(sorted(required_os))}; current OS is {current_os}.",
            )
        return PluginHealth("ok")

    @staticmethod
    def _normalize_health(value: Any) -> PluginHealth:
        if isinstance(value, PluginHealth):
            return value
        if isinstance(value, dict):
            status = value.get("status", "ok" if value.get("ok") else "error")
            message = value.get("message", "Ready" if status == "ok" else "Health check failed.")
            if status not in {"ok", "missing_key", "missing_package", "error"}:
                return PluginHealth("error", "Plugin returned an invalid health status.")
            return PluginHealth(status, str(message))
        if value is True:
            return PluginHealth("ok")
        if value is False:
            return PluginHealth("error", "Health check failed.")
        if isinstance(value, str):
            return PluginHealth("ok" if value == "ok" else "error", value)
        return PluginHealth("error", "Plugin returned an invalid health check result.")

    def reload(self) -> dict[str, Any]:
        """Tear down and rediscover every plugin package without stopping Sunday."""
        with self._lock:
            for entry in self.plugins.values():
                try:
                    entry["instance"].teardown()
                except Exception:
                    self.logger.exception(
                        "Plugin %s teardown failed.", entry["manifest"].id
                    )
            self.plugins = {}
            self.broken_plugins = {}
            self.load_errors = {}
            self.config = SundayConfig.load(self.base_dir)
            self.registry = PluginRegistry(
                kill_switch=self.config.settings.plugins_killed,
                activity_callback=self._save_activity,
            )
            self.registry.activity = self._load_activity()
            self.plugin_dir.mkdir(parents=True, exist_ok=True)
            categories = self._categories()
            for package_dir in sorted(self.plugin_dir.iterdir()):
                if (
                    not package_dir.is_dir()
                    or package_dir.name.startswith("_")
                    or package_dir.name == "__pycache__"
                ):
                    continue
                plugin_id = package_dir.name
                manifest_path = package_dir / "plugin.json"
                raw = None
                manifest = None
                try:
                    raw = json.loads(manifest_path.read_text(encoding="utf-8"))
                    manifest = validate_manifest(raw, categories)
                    if manifest.id != plugin_id:
                        raise ValueError(
                            f"Manifest id {manifest.id!r} does not match folder {plugin_id!r}."
                        )
                    requirement_health = self._requirements_health(manifest)
                    module = self._module_for(plugin_id, package_dir)
                    plugin_class = getattr(module, "Plugin", None)
                    if plugin_class is None:
                        raise ValueError("Plugin package must export a Plugin class.")
                    instance = plugin_class()
                    settings = self.config.settings.plugin_settings.get(plugin_id, {})
                    context = PluginContext(
                        plugin_id,
                        self.storage_dir / plugin_id,
                        set(manifest.permissions),
                        settings,
                        schedule=self._schedule,
                        cancel_job=self.scheduler.cancel,
                        logger=logging.getLogger(f"sunday.plugin.{plugin_id}"),
                        **self.context_options,
                    )
                    instance.setup(context)
                    health = (
                        requirement_health
                        if requirement_health.status != "ok"
                        else self._normalize_health(instance.health_check())
                    )
                    enabled = self.config.settings.plugins_enabled.get(plugin_id, True)
                    entry = {
                        "manifest": manifest,
                        "instance": instance,
                        "context": context,
                        "health": health,
                        "enabled": enabled,
                    }
                    self.plugins[plugin_id] = entry
                    self._register_tools(
                        entry,
                        enabled=health.ok and enabled and not self.registry.kill_switch,
                    )
                except Exception as error:
                    self.load_errors[plugin_id] = str(error)
                    self.plugins.pop(plugin_id, None)
                    self.broken_plugins[plugin_id] = self._broken_plugin_card(
                        plugin_id, raw, str(error)
                    )
                    self.logger.exception("Could not load plugin %s.", plugin_id)
            return self.snapshot()

    def _register_tools(self, entry: dict[str, Any], *, enabled: bool) -> None:
        manifest = entry["manifest"]
        duplicate = [
            declaration.name
            for declaration in manifest.tools
            if self.registry.get(declaration.name) is not None
        ]
        if duplicate:
            raise ToolError(
                "Duplicate tool name(s): " + ", ".join(sorted(duplicate))
            )
        for declaration in manifest.tools:
            declared_permissions = declaration.permissions or manifest.permissions

            def invoke(
                _tool_name=declaration.name,
                _permissions=declared_permissions,
                _entry=entry,
                **arguments,
            ):
                for permission in _permissions:
                    _entry["context"].require_permission(permission)
                result = _entry["instance"].handle(_tool_name, arguments)
                if isinstance(result, PluginResult):
                    return result
                if isinstance(result, dict):
                    return result
                if isinstance(result, str):
                    return PluginResult(True, result, result)
                raise ToolError(
                    f"Plugin {_entry['manifest'].id} returned an invalid tool result."
                )

            self.registry.register(ToolSpec(
                name=declaration.name,
                description=declaration.description,
                parameters=declaration.parameters,
                run=invoke,
                requires_confirmation=declaration.risk in {"confirm", "dangerous"},
                risk=declaration.risk,
                permissions=declared_permissions,
                plugin_id=manifest.id,
                category=manifest.category,
                enabled=enabled,
                examples=declaration.examples or manifest.examples,
            ))

    def _schedule(self, plugin_id, job_id, run_at, tool_name, arguments):
        tool = self.registry.get(tool_name)
        if tool is None or tool.plugin_id != plugin_id:
            raise ToolError("Scheduled jobs must call a tool owned by the plugin.")
        if tool.risk != "safe":
            raise ToolError("Only safe plugin tools can run as background jobs.")
        return self.scheduler.schedule(plugin_id, job_id, run_at, tool_name, arguments)

    def _execute_scheduled(self, plugin_id, tool_name, arguments):
        tool = self.registry.get(tool_name)
        if tool is None or tool.plugin_id != plugin_id or tool.risk != "safe":
            raise ToolError("Scheduled tool is no longer enabled or safe.")
        return self.registry.run(tool_name, arguments)

    def set_enabled(self, plugin_id: str, enabled: bool) -> dict[str, Any]:
        if plugin_id not in self.plugins:
            raise KeyError(f"Plugin is not installed: {plugin_id}")
        values = self.config.settings.to_dict()
        values["plugins_enabled"][plugin_id] = bool(enabled)
        self.config.save_settings(values)
        return self.reload()

    def set_plugin_settings(self, plugin_id: str, values: dict[str, Any]) -> dict[str, Any]:
        entry = self.plugins.get(plugin_id)
        if entry is None:
            raise KeyError(f"Plugin is not installed: {plugin_id}")
        declarations = {setting["key"]: setting for setting in entry["manifest"].settings}
        if not isinstance(values, dict) or set(values) - declarations.keys():
            raise ValueError("Plugin settings contain unknown keys.")
        merged = dict(self.config.settings.plugin_settings.get(plugin_id, {}))
        for key, value in values.items():
            setting_type = declarations[key]["type"]
            expected = {
                "string": str,
                "integer": int,
                "number": (int, float),
                "boolean": bool,
            }[setting_type]
            if isinstance(value, bool) and setting_type in {"integer", "number"}:
                raise TypeError(f"Setting {key} has the wrong type.")
            if not isinstance(value, expected):
                raise TypeError(f"Setting {key} has the wrong type.")
            merged[key] = value
        settings = self.config.settings.to_dict()
        settings["plugin_settings"][plugin_id] = merged
        self.config.save_settings(settings)
        self.reload()
        return merged

    def health_check(self, plugin_id: str) -> dict:
        entry = self.plugins.get(plugin_id)
        if entry is None:
            if plugin_id in self.broken_plugins:
                return {
                    "status": "error",
                    "message": self.broken_plugins[plugin_id]["health"]["message"],
                }
            raise KeyError(f"Plugin is not installed: {plugin_id}")
        try:
            health = self._requirements_health(entry["manifest"])
            if health.ok:
                health = self._normalize_health(entry["instance"].health_check())
        except Exception as error:
            health = PluginHealth("error", str(error))
        entry["health"] = health
        self.reload()
        health = self.plugins[plugin_id]["health"]
        return {"status": health.status, "message": health.message}

    def set_kill_switch(self, disabled: bool) -> bool:
        settings = self.config.settings.to_dict()
        settings["plugins_killed"] = bool(disabled)
        self.config.save_settings(settings)
        self.reload()
        return self.registry.kill_switch

    def snapshot(self) -> dict[str, Any]:
        return {
            "plugins": [
                *(
                    self._plugin_card(plugin_id, entry)
                    for plugin_id, entry in sorted(self.plugins.items())
                ),
                *(self.broken_plugins[plugin_id] for plugin_id in sorted(self.broken_plugins)),
            ],
            "errors": dict(self.load_errors),
            "kill_switch": self.registry.kill_switch,
        }

    @staticmethod
    def _broken_plugin_card(plugin_id: str, raw: Any, message: str) -> dict[str, Any]:
        source = raw if isinstance(raw, dict) else {}
        list_ids = source.get("list_ids", [])
        if not isinstance(list_ids, list):
            list_ids = []
        valid_ids = []
        for value in list_ids:
            if isinstance(value, int) and not isinstance(value, bool) and 1 <= value <= 1000:
                valid_ids.append(f"{value:04d}")
        return {
            "manifest": {
                "id": plugin_id,
                "name": source.get("name") if isinstance(source.get("name"), str) else plugin_id,
                "version": source.get("version") if isinstance(source.get("version"), str) else "—",
                "description": source.get("description") if isinstance(source.get("description"), str) else "Plugin could not be loaded.",
                "author": source.get("author") if isinstance(source.get("author"), str) else "—",
                "category": source.get("category") if isinstance(source.get("category"), str) else "Unknown",
                "list_ids": valid_ids,
                "tools": [],
                "permissions": [],
                "requires": {},
                "settings": [],
                "examples": [],
                "icon": "⚠",
            },
            "enabled": False,
            "health": {"status": "error", "message": message},
            "setting_values": {},
        }

    @staticmethod
    def _plugin_card(plugin_id: str, entry: dict[str, Any]) -> dict[str, Any]:
        manifest = entry["manifest"]
        health = entry["health"]
        return {
            "manifest": {
                "id": manifest.id,
                "name": manifest.name,
                "version": manifest.version,
                "description": manifest.description,
                "author": manifest.author,
                "category": manifest.category,
                "list_ids": [f"{number:04d}" for number in manifest.list_ids],
                "tools": [
                    {
                        "name": tool.name,
                        "description": tool.description,
                        "parameters": tool.parameters,
                        "risk": tool.risk,
                        "permissions": list(tool.permissions),
                    }
                    for tool in manifest.tools
                ],
                "permissions": list(manifest.permissions),
                "requires": manifest.requires,
                "settings": list(manifest.settings),
                "examples": list(manifest.examples),
                "icon": manifest.icon,
            },
            "enabled": bool(entry["enabled"]),
            "health": {"status": health.status, "message": health.message},
            "setting_values": {
                setting["key"]: self.config.settings.plugin_settings.get(
                    plugin_id, {}
                ).get(setting["key"], setting["default"])
                for setting in manifest.settings
            },
        }

    def catalog(self, *, query: str = "", section: str = "", status: str = "") -> dict:
        items = parse_catalog(self.catalog_path)
        projected = project_status(items, self.snapshot()["plugins"], self.load_errors)
        needle = query.casefold().strip()
        selected = [
            item
            for item in projected
            if (not needle or needle in item.title.casefold()
                or needle in item.description.casefold()
                or needle in item.id_text)
            and (not section or item.section == section)
            and (not status or item.status == status)
        ]
        all_items = [item.to_dict() for item in projected]
        installed = {
            plugin["manifest"]["id"]: plugin
            for plugin in self.snapshot()["plugins"]
        }
        counts = {
            "total": len(projected),
            "covered": sum(item.status != "planned" for item in projected),
            "enabled": sum(item.status == "enabled" for item in projected),
            "disabled": sum(item.status == "disabled" for item in projected),
            "error": sum(item.status == "error" for item in projected),
            "installed_plugins": len(installed),
            "sections": {},
        }
        for item in projected:
            section_counts = counts["sections"].setdefault(
                item.section,
                {"total": 0, "covered": 0, "enabled": 0, "disabled": 0, "error": 0},
            )
            section_counts["total"] += 1
            if item.status != "planned":
                section_counts["covered"] += 1
            if item.status in {"enabled", "disabled", "error"}:
                section_counts[item.status] += 1
        return {
            "items": [item.to_dict() for item in selected],
            "coverage": counts,
            "sections": sorted(counts["sections"]),
            "plugins": list(installed.values()),
            "activity": list(self.registry.activity),
        }

    def close(self) -> None:
        self.scheduler.stop()
        for entry in self.plugins.values():
            try:
                entry["instance"].teardown()
            except Exception:
                self.logger.exception(
                    "Plugin %s teardown failed.", entry["manifest"].id
                )
