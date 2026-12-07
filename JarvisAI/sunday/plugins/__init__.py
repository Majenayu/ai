"""Plugin contracts, discovery, registry, and capability management."""

from .base import PluginContext, PluginHealth, PluginResult
from .loader import PluginManager
from .manifest import PluginManifest, validate_manifest
from .registry import PluginRegistry, ToolError, ToolSpec

__all__ = [
    "PluginContext",
    "PluginHealth",
    "PluginManager",
    "PluginManifest",
    "PluginRegistry",
    "PluginResult",
    "ToolError",
    "ToolSpec",
    "validate_manifest",
]
