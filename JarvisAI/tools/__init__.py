from .core import register_core_tools
from .apps import register_app_tools
from .registry import ToolError, ToolRegistry, ToolSpec, build_registry


def create_registry():
    registry = ToolRegistry()
    register_core_tools(registry)
    register_app_tools(registry)
    return registry


__all__ = [
    "ToolError",
    "ToolRegistry",
    "ToolSpec",
    "build_registry",
    "create_registry",
]
