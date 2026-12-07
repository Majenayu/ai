"""Gmail reading, drafting, and confirmation-gated actions plugin."""

from sunday.plugins.adapters import LegacyToolsPlugin
from sunday.plugins.base import PluginHealth
from .actions import CREDENTIALS_PATH, TOKEN_PATH, register_mail_tools


class Plugin(LegacyToolsPlugin):
    register_tools = staticmethod(register_mail_tools)

    def health_check(self):
        if not __import__("os").path.isfile(CREDENTIALS_PATH) and not __import__(
            "os"
        ).path.isfile(TOKEN_PATH):
            return PluginHealth(
                "missing_key",
                "Add a Google Desktop OAuth client as credentials.json.",
            )
        return PluginHealth("ok")
