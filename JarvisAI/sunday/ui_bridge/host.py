"""Full-size Sunday HUD hosted by pywebview in a separate process."""

import argparse
import json
import os
from pathlib import Path
import threading
import time
import traceback

from .hud import HudBridge
from sunday.config import SundayConfig


BASE_DIR = Path(__file__).resolve().parents[2]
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
        "--demo-page",
        choices=("home", "agents", "powers", "activity"),
        help="Open a HUD view directly in demo mode.",
    )
    parser.add_argument(
        "--demo-tab",
        choices=("installed", "catalog", "activity"),
        help="Select the Powers sub-tab in demo mode.",
    )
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
    if (args.demo_state or args.demo_page or args.demo_tab) and not args.demo:
        parser.error("Demo view options require --demo.")
    if args.demo_tab and args.demo_page not in {"powers", "activity"}:
        parser.error("--demo-tab requires --demo-page powers or activity.")
    if not UI_FILE.is_file():
        raise FileNotFoundError(f"HUD page was not found: {UI_FILE}")

    config = SundayConfig.load(BASE_DIR)
    error_path = str(config.hud_error_file)
    try:
        import webview

        bridge = HudBridge(
            BASE_DIR,
            assistant_pid=args.assistant_pid,
            events_path=config.event_file,
            status_path=config.status_file,
            commands_dir=config.commands_dir,
            window_commands_dir=config.window_commands_dir,
            hud_control_dir=config.hud_control_dir,
            settings_path=config.settings_path,
            demo=args.demo,
            demo_state=args.demo_state,
        )
        settings = bridge.get_settings()
        page_url = UI_FILE.as_uri()
        if args.demo:
            page_url += "?demo=1"
            if args.demo_state:
                page_url += f"&state={args.demo_state}"
            if args.demo_page:
                page_url += f"&page={args.demo_page}"
            if args.demo_tab:
                page_url += f"&tab={args.demo_tab}"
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
        page_loaded = threading.Event()

        def on_window_loaded(*_args):
            page_loaded.set()

        def on_window_closed(*_args):
            # pywebview also fires "closed" when WebView2 fails to initialise.
            # Only a HUD that actually loaded may close the whole app; otherwise
            # gui.py notices the HUD exit and falls back to the Tkinter view.
            if not args.demo and page_loaded.is_set():
                bridge.close_app()

        window.events.loaded += on_window_loaded
        window.events.closed += on_window_closed
        threading.Thread(
            target=_watch_hud_controls,
            args=(
                window,
                config.hud_control_dir,
                stopping,
            ),
            daemon=True,
        ).start()
        try:
            webview.start(debug=args.debug)
        finally:
            stopping.set()
            bridge.close_powers()
    except Exception as error:
        _write_startup_error(error_path, error)
        print(f"Sunday WebView HUD could not start: {error}")
        if args.debug:
            traceback.print_exc()
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
