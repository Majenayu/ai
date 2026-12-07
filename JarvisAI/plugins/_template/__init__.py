"""Minimal plugin package used by the Sunday plugin generator."""

from sunday.plugins.base import Plugin, PluginHealth, PluginResult


class HelloWorldPlugin(Plugin):
    """A safe example power with one tool."""

    def health_check(self):
        return PluginHealth("ok")

    def handle(self, tool_name, arguments):
        if tool_name != "say_hello" or arguments:
            return PluginResult(False, "I couldn't run that example power.", "Invalid request.")
        return PluginResult(True, "Hello! The plugin system is working.", "Hello from the template plugin.")


Plugin = HelloWorldPlugin
