from .core import register_core_tools, register_system_tools
from .apps import register_app_tools
from .maps import register_map_tools
from .mail import register_mail_tools
from .registry import ToolError, ToolRegistry, ToolSpec, build_registry


def create_registry():
    return build_registry(
        register_core_tools,
        register_system_tools,
        register_app_tools,
        register_map_tools,
        register_mail_tools,
    )


__all__ = [
    "ToolError",
    "ToolRegistry",
    "ToolSpec",
    "build_registry",
    "create_registry",
]
