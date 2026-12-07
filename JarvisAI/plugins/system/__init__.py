"""Confirmed Windows shutdown and restart plugin."""

from sunday.plugins.adapters import LegacyToolsPlugin
from plugins.core.actions import register_system_tools


class Plugin(LegacyToolsPlugin):
    register_tools = staticmethod(register_system_tools)
