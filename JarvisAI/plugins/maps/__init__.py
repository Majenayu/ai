"""OpenStreetMap-based place lookup and directions plugin."""

from sunday.plugins.adapters import LegacyToolsPlugin
from .actions import register_map_tools


class Plugin(LegacyToolsPlugin):
    register_tools = staticmethod(register_map_tools)
