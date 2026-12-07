"""Compatibility adapter for migrating Sunday's existing tool handlers."""

from typing import Callable

from .base import Plugin, PluginContext, PluginHealth, PluginResult
from .registry import PluginRegistry


class LegacyToolsPlugin(Plugin):
    """Expose an existing registrar through the new structured plugin contract."""

    register_tools: Callable[[PluginRegistry], None]

    def setup(self, context: PluginContext) -> None:
        super().setup(context)
        self._legacy_registry = PluginRegistry(enforce_confirmations=False)
        self.register_tools(self._legacy_registry)

    def handle(self, tool_name: str, arguments: dict) -> PluginResult:
        response = self._legacy_registry.run(tool_name, arguments)
        return PluginResult(ok=True, speech=response, display=response)
