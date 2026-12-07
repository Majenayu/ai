"""Public plugin context and result contracts."""

from dataclasses import dataclass, field
import logging
from pathlib import Path
from typing import Any, Callable


@dataclass(frozen=True)
class PluginResult:
    """Structured result returned by every plugin tool handler."""

    ok: bool
    speech: str
    display: str
    data: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class PluginHealth:
    """Normalized plugin health-check result."""

    status: str
    message: str = "Ready"

    @property
    def ok(self) -> bool:
        return self.status == "ok"


class PluginContext:
    """Narrow set of safe services made available to a plugin."""

    def __init__(
        self,
        plugin_id: str,
        storage_dir: str | Path,
        permissions: set[str] | frozenset[str],
        settings: dict[str, Any] | None = None,
        *,
        speak: Callable[[str], Any] | None = None,
        notify: Callable[[str, dict[str, Any]], Any] | None = None,
        confirm: Callable[[str], bool] | None = None,
        schedule: Callable[..., str] | None = None,
        cancel_job: Callable[[str], bool] | None = None,
        logger: logging.Logger | None = None,
    ):
        self.plugin_id = plugin_id
        self.storage_dir = Path(storage_dir).resolve()
        self.storage_dir.mkdir(parents=True, exist_ok=True)
        self.permissions = frozenset(permissions)
        self._settings = dict(settings or {})
        self._speak = speak or (lambda _text: None)
        self._notify = notify or (lambda _event, _payload: None)
        self._confirm = confirm or (lambda _action: False)
        self._schedule = schedule
        self._cancel_job = cancel_job
        self._logger = logger or logging.getLogger(f"sunday.plugin.{plugin_id}")

    def require_permission(self, permission: str) -> None:
        """Reject a capability the plugin did not declare in its manifest."""
        if permission not in self.permissions:
            raise PermissionError(
                f"Plugin {self.plugin_id} did not declare permission {permission!r}."
            )

    def speak(self, text: str) -> Any:
        return self._speak(str(text))

    def notify_ui(self, event: str, payload: dict[str, Any] | None = None) -> Any:
        return self._notify(event, payload or {})

    def ask_for_spoken_confirmation(self, action: str) -> bool:
        return bool(self._confirm(str(action)))

    def get_setting(self, key: str, default: Any = None) -> Any:
        return self._settings.get(key, default)

    def log(self, message: str, *args: Any) -> None:
        self._logger.info(message, *args)

    def schedule_background_job(
        self,
        job_id: str,
        run_at: float,
        tool_name: str,
        arguments: dict[str, Any],
    ) -> str:
        if self._schedule is None:
            raise RuntimeError("The Sunday scheduler is unavailable.")
        return self._schedule(self.plugin_id, job_id, run_at, tool_name, arguments)

    def cancel_background_job(self, job_id: str) -> bool:
        if self._cancel_job is None:
            return False
        return bool(self._cancel_job(self.plugin_id, job_id))

    def storage_path(self, relative_path: str) -> Path:
        """Resolve a file path constrained to this plugin's storage directory."""
        target = (self.storage_dir / relative_path).resolve()
        if target != self.storage_dir and self.storage_dir not in target.parents:
            raise ValueError("Plugin storage paths must remain inside plugin storage.")
        return target


class Plugin:
    """Base class for plugin packages."""

    def setup(self, context: PluginContext) -> None:
        self.context = context

    def teardown(self) -> None:
        return None

    def health_check(self) -> PluginHealth:
        return PluginHealth("ok")

    def handle(self, tool_name: str, arguments: dict[str, Any]) -> PluginResult:
        raise NotImplementedError
