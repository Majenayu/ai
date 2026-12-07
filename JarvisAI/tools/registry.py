"""Compatibility exports for the shared plugin tool registry."""

from sunday.plugins.registry import (
    PluginRegistry as ToolRegistry,
    ToolError,
    ToolSpec,
    build_registry,
    parse_intent,
    validate_arguments,
)

__all__ = [
    "ToolError",
    "ToolRegistry",
    "ToolSpec",
    "build_registry",
    "parse_intent",
    "validate_arguments",
]
