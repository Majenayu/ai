"""Local note editor plugin for Forge."""

from pathlib import Path

from sunday.plugins.base import Plugin, PluginHealth, PluginResult


class NotesPlugin(Plugin):
    def health_check(self):
        return PluginHealth("ok")

    def _note_path(self, name):
        safe = "".join(ch for ch in name if ch.isalnum() or ch in ("-", "_", " ")).strip()
        safe = safe or "note"
        return self.context.storage_path(f"{safe}.txt")

    def handle(self, tool_name, arguments):
        if tool_name == "save_note":
            path = self._note_path(str(arguments["name"]))
            Path(path).write_text(str(arguments["text"]), encoding="utf-8")
            return PluginResult(True, "Your note was saved.", f"Saved {path.name}.")
        if tool_name == "list_notes":
            rows = []
            for path in sorted(self.context.storage_dir.glob("*.txt")):
                rows.append({
                    "title": path.stem,
                    "subtitle": path.read_text(encoding="utf-8")[:180],
                    "time": path.stat().st_mtime,
                })
            return PluginResult(True, "Here are your local notes.", "Local notes.", {"rows": rows})
        return PluginResult(False, "I couldn't run that note action.", "Unknown tool.")

    VERIFIED_TOOLS = ("save_note",)

    def verify(self, tool_name, arguments, result):
        """save_note is verified only if the file now holds exactly the text."""
        if tool_name != "save_note" or not result.ok:
            return None
        path = self._note_path(str(arguments["name"]))
        return path.is_file() and path.read_text(encoding="utf-8") == str(arguments["text"])


Plugin = NotesPlugin
