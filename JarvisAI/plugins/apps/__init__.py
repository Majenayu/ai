"""Allowlisted desktop application and system-control plugin."""

from sunday.plugins.adapters import LegacyToolsPlugin
from .actions import register_app_tools


class Plugin(LegacyToolsPlugin):
    register_tools = staticmethod(register_app_tools)
