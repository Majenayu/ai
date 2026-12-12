"""Plugin contracts, discovery, registry, and capability management."""

from .base import PluginContext, PluginHealth, PluginResult
from .loader import PluginManager
from .manifest import PluginManifest, validate_manifest
from .registry import PluginRegistry, ToolError, ToolSpec
from .skills import SkillPlugin, SkillSpec, skill

__all__ = [
    "PluginContext",
    "PluginHealth",
    "PluginManager",
    "PluginManifest",
    "PluginRegistry",
    "PluginResult",
    "SkillPlugin",
    "SkillSpec",
    "ToolError",
    "ToolSpec",
    "skill",
    "validate_manifest",
]
