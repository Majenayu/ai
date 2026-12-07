"""Everyday date, time, and web-search plugin."""

from sunday.plugins.adapters import LegacyToolsPlugin
from .actions import register_core_tools


class Plugin(LegacyToolsPlugin):
    register_tools = staticmethod(register_core_tools)
