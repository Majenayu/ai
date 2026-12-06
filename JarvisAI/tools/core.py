from datetime import datetime
from urllib.parse import quote_plus
import os
import subprocess
import webbrowser

from .registry import ToolRegistry, ToolSpec


def _time() -> str:
    return f"It's {datetime.now().strftime('%I:%M %p')}."


def _date() -> str:
    return f"Today is {datetime.now().strftime('%B %d, %Y')}."


def _open_chrome() -> str:
    paths = [
        os.path.expandvars(r"%ProgramFiles%\Google\Chrome\Application\chrome.exe"),
        os.path.expandvars(r"%ProgramFiles(x86)%\Google\Chrome\Application\chrome.exe"),
        os.path.expandvars(r"%LocalAppData%\Google\Chrome\Application\chrome.exe"),
    ]
    for path in paths:
        if os.path.isfile(path):
            subprocess.Popen([path])
            return "Opening Chrome."
    return "I couldn't find Chrome on this computer."


def _search_web(query: str) -> str:
    webbrowser.open(f"https://www.google.com/search?q={quote_plus(query)}")
    return f"Searching the web for {query}."


def _shutdown() -> str:
    if os.name != "nt":
        return "System shutdown is only available on Windows."
    subprocess.run(["shutdown", "/s", "/t", "0"], check=True)
    return "Shutting down."


def _restart() -> str:
    if os.name != "nt":
        return "System restart is only available on Windows."
    subprocess.run(["shutdown", "/r", "/t", "0"], check=True)
    return "Restarting."


def register_core_tools(registry: ToolRegistry) -> None:
    no_arguments = {
        "type": "object",
        "properties": {},
        "required": [],
        "additionalProperties": False,
    }
    registry.register(ToolSpec(
        name="get_time",
        description="Tell the user the current local time.",
        parameters=no_arguments,
        run=_time,
    ))
    registry.register(ToolSpec(
        name="get_date",
        description="Tell the user today's date.",
        parameters=no_arguments,
        run=_date,
    ))
    registry.register(ToolSpec(
        name="open_chrome",
        description="Open the allowlisted Chrome browser.",
        parameters=no_arguments,
        run=_open_chrome,
    ))
    registry.register(ToolSpec(
        name="search_web",
        description="Search the web for the user's query.",
        parameters={
            "type": "object",
            "properties": {
                "query": {"type": "string", "minLength": 1, "maxLength": 300}
            },
            "required": ["query"],
            "additionalProperties": False,
        },
        run=_search_web,
    ))
    registry.register(ToolSpec(
        name="shutdown",
        description="Shut down this Windows computer. Requires spoken confirmation.",
        parameters=no_arguments,
        run=_shutdown,
        requires_confirmation=True,
    ))
    registry.register(ToolSpec(
        name="restart",
        description="Restart this Windows computer. Requires spoken confirmation.",
        parameters=no_arguments,
        run=_restart,
        requires_confirmation=True,
    ))
