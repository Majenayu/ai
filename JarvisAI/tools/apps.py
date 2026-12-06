from datetime import datetime
import os
import subprocess

from .registry import ToolError, ToolRegistry, ToolSpec


ALLOWED_APPS = {
    "chrome": {
        "titles": ("Google Chrome", "Chrome"),
        "paths": (
            os.path.expandvars(r"%ProgramFiles%\Google\Chrome\Application\chrome.exe"),
            os.path.expandvars(r"%ProgramFiles(x86)%\Google\Chrome\Application\chrome.exe"),
            os.path.expandvars(r"%LocalAppData%\Google\Chrome\Application\chrome.exe"),
        ),
    }
}


def launch_app(app: str) -> str:
    config = ALLOWED_APPS.get(app)
    if config is None:
        raise ToolError(f"App is not allowlisted: {app}")
    for path in config["paths"]:
        if os.path.isfile(path):
            subprocess.Popen([path])
            return f"Opening {app}."
    return f"I couldn't find {app} on this computer."


def _find_window(app: str):
    config = ALLOWED_APPS.get(app)
    if config is None:
        raise ToolError(f"App is not allowlisted: {app}")
    try:
        import pygetwindow
    except ImportError as e:
        raise ToolError("Window control requires PyGetWindow on Windows.") from e

    for title in config["titles"]:
        windows = pygetwindow.getWindowsWithTitle(title)
        if windows:
            return windows[0]
    return None


def focus_window(app: str) -> str:
    window = _find_window(app)
    if window is None:
        return f"No {app} window is open."
    window.activate()
    return f"Focused {app}."


def close_window(app: str) -> str:
    window = _find_window(app)
    if window is None:
        return f"No {app} window is open."
    window.close()
    return f"Closed the {app} window."


def control_volume(action: str, level: int | None = None) -> str:
    if action == "set" and level is None:
        raise ToolError("The set-volume action requires a level.")
    if action != "set" and level is not None:
        raise ToolError("A level can only be used with the set-volume action.")

    try:
        from pycaw.pycaw import AudioUtilities
    except ImportError as e:
        raise ToolError("Volume control requires pycaw on Windows.") from e
    if os.name != "nt":
        raise ToolError("Volume control is only available on Windows.")

    endpoint = AudioUtilities.GetSpeakers().EndpointVolume
    current = endpoint.GetMasterVolumeLevelScalar()
    if action == "up":
        new_level = min(1.0, current + 0.1)
        endpoint.SetMasterVolumeLevelScalar(new_level, None)
    elif action == "down":
        new_level = max(0.0, current - 0.1)
        endpoint.SetMasterVolumeLevelScalar(new_level, None)
    elif action == "set":
        new_level = level / 100
        endpoint.SetMasterVolumeLevelScalar(new_level, None)
    elif action == "mute":
        endpoint.SetMute(1, None)
        return "Muted the system volume."
    elif action == "unmute":
        endpoint.SetMute(0, None)
        return "Unmuted the system volume."
    else:
        raise ToolError(f"Unsupported volume action: {action}")
    return f"Set the system volume to {round(new_level * 100)} percent."


def take_screenshot() -> str:
    if os.name != "nt":
        raise ToolError("Screenshots are only available on Windows.")
    try:
        from PIL import ImageGrab
    except ImportError as e:
        raise ToolError("Screenshots require Pillow.") from e

    screenshot_dir = os.path.join(os.path.dirname(os.path.dirname(__file__)), "screenshots")
    os.makedirs(screenshot_dir, exist_ok=True)
    path = os.path.join(
        screenshot_dir, f"screenshot-{datetime.now().strftime('%Y%m%d-%H%M%S')}.png"
    )
    image = ImageGrab.grab()
    image.save(path)
    return f"Screenshot saved to {path}."


def register_app_tools(registry: ToolRegistry) -> None:
    registry.register(ToolSpec(
        name="launch_app",
        description="Launch an allowlisted desktop application.",
        parameters={
            "type": "object",
            "properties": {
                "app": {"type": "string", "enum": list(ALLOWED_APPS)}
            },
            "required": ["app"],
            "additionalProperties": False,
        },
        run=launch_app,
    ))
    registry.register(ToolSpec(
        name="focus_window",
        description="Focus an existing window belonging to an allowlisted app.",
        parameters={
            "type": "object",
            "properties": {
                "app": {"type": "string", "enum": list(ALLOWED_APPS)}
            },
            "required": ["app"],
            "additionalProperties": False,
        },
        run=focus_window,
    ))
    registry.register(ToolSpec(
        name="close_window",
        description="Close an allowlisted app window. Requires spoken confirmation.",
        parameters={
            "type": "object",
            "properties": {
                "app": {"type": "string", "enum": list(ALLOWED_APPS)}
            },
            "required": ["app"],
            "additionalProperties": False,
        },
        run=close_window,
        requires_confirmation=True,
    ))
    registry.register(ToolSpec(
        name="control_volume",
        description="Set, raise, lower, mute, or unmute Windows system volume.",
        parameters={
            "type": "object",
            "properties": {
                "action": {
                    "type": "string",
                    "enum": ["up", "down", "mute", "unmute", "set"],
                },
                "level": {"type": "integer", "minimum": 0, "maximum": 100},
            },
            "required": ["action"],
            "additionalProperties": False,
        },
        run=control_volume,
    ))
    registry.register(ToolSpec(
        name="take_screenshot",
        description="Capture the desktop and save a PNG locally.",
        parameters={
            "type": "object",
            "properties": {},
            "required": [],
            "additionalProperties": False,
        },
        run=take_screenshot,
    ))
