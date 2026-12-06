"""Full-size Sunday HUD hosted by pywebview in a separate process."""

import argparse
import json
import os
from pathlib import Path
import threading
import time
import traceback

from hud_bridge import HudBridge


BASE_DIR = Path(__file__).resolve().parent
UI_FILE = BASE_DIR / "ui" / "index.html"


def _write_startup_error(path, error):
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    temporary = target.with_suffix(".tmp")
    temporary.write_text(
        json.dumps({"error": str(error), "timestamp": time.time()}),
        encoding="utf-8",
    )
    os.replace(temporary, target)


def _watch_hud_controls(window, control_dir, stopping):
    directory = Path(control_dir)
    directory.mkdir(parents=True, exist_ok=True)
    while not stopping.wait(0.1):
        for path in sorted(directory.glob("*.json")):
            try:
                command = json.loads(path.read_text(encoding="utf-8"))
                path.unlink()
                if not isinstance(command, dict):
                    raise ValueError("HUD control command must be a JSON object.")
                action = command.get("action")
                if action == "show_hud":
                    window.show()
                elif action == "close_hud":
                    window.destroy()
                    stopping.set()
                    return
            except (OSError, ValueError, json.JSONDecodeError) as error:
                print(f"Could not process HUD control {path}: {error}")
                try:
                    path.unlink()
                except OSError:
                    pass


def main(argv=None):
    parser = argparse.ArgumentParser(description="Run Sunday's local WebView HUD.")
    parser.add_argument("--demo", action="store_true", help="Run the labelled visual demo.")
    parser.add_argument(
        "--demo-state",
        choices=(
            "idle", "listening", "recognizing", "thinking", "speaking",
            "confirmation", "error", "offline",
        ),
        help="Hold one state for screenshot/layout review (demo mode only).",
    )
    parser.add_argument("--assistant-pid", type=int)
    parser.add_argument("--width", type=int, default=1440)
    parser.add_argument("--height", type=int, default=900)
    parser.add_argument("--hidden", action="store_true")
    parser.add_argument("--debug", action="store_true")
    args = parser.parse_args(argv)
    if args.demo_state and not args.demo:
        parser.error("--demo-state requires --demo.")
    if not UI_FILE.is_file():
        raise FileNotFoundError(f"HUD page was not found: {UI_FILE}")

    error_path = os.environ.get(
        "SUNDAY_HUD_ERROR_FILE", str(BASE_DIR / "sunday_hud_error.json")
    )
    try:
        import webview

        bridge = HudBridge(
            BASE_DIR,
            assistant_pid=args.assistant_pid,
            events_path=os.environ.get("SUNDAY_EVENT_FILE"),
            status_path=os.environ.get("SUNDAY_STATUS_FILE"),
            commands_dir=os.environ.get("SUNDAY_COMMANDS_DIR"),
            window_commands_dir=os.environ.get("SUNDAY_WINDOW_COMMANDS_DIR"),
            hud_control_dir=os.environ.get("SUNDAY_HUD_CONTROL_DIR"),
            settings_path=os.environ.get("SUNDAY_SETTINGS_FILE"),
            demo=args.demo,
            demo_state=args.demo_state,
        )
        settings = bridge.get_settings()
        page_url = UI_FILE.as_uri()
        if args.demo:
            page_url += "?demo=1"
            if args.demo_state:
                page_url += f"&state={args.demo_state}"
        window = webview.create_window(
            "S.U.N.D.A.Y. // AI CONTROL SYSTEM",
            url=page_url,
            js_api=bridge,
            width=max(760, args.width),
            height=max(500, args.height),
            min_size=(760, 500),
            resizable=True,
            hidden=args.hidden or settings["start_minimized"],
            on_top=settings["always_on_top"],
            background_color="#05070d",
            text_select=True,
        )
        bridge.window = window
        stopping = threading.Event()

        def on_window_closed(*_args):
            if not args.demo:
                bridge.close_app()

        window.events.closed += on_window_closed
        threading.Thread(
            target=_watch_hud_controls,
            args=(
                window,
                os.environ.get(
                    "SUNDAY_HUD_CONTROL_DIR",
                    str(BASE_DIR / "sunday_hud_control"),
                ),
                stopping,
            ),
            daemon=True,
        ).start()
        try:
            webview.start(debug=args.debug)
        finally:
            stopping.set()
    except Exception as error:
        _write_startup_error(error_path, error)
        print(f"Sunday WebView HUD could not start: {error}")
        if args.debug:
            traceback.print_exc()
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
