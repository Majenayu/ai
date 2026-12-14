import json
import math
import os
from pathlib import Path
import queue
import subprocess
import sys
import threading
import time
import tkinter as tk
from tkinter import ttk
import uuid

from gui_state import event_message, reduce_status
from hud_bridge import start_process, stop_process
from sunday.config import SundayConfig, SundaySettings, clamp_wake_word_threshold
from sunday.plugins.loader import PluginManager


BASE_DIR = Path(__file__).resolve().parent
DEFAULT_SETTINGS = SundaySettings().to_dict()
COLORS = {
    "background": "#0a0a1a",
    "surface": "#111a2b",
    "panel": "#162238",
    "cyan": "#00e5ee",
    "green": "#33ffbb",
    "text": "#d9f7ff",
    "muted": "#8192a8",
    "warning": "#b9a36b",
    "user_bubble": "#153a4a",
    "assistant_bubble": "#17273a",
    "error": "#a65a62",
}


class SundayDashboard:
    def __init__(self, root):
        self.root = root
        self.root.title("Sunday Assistant")
        self.root.configure(bg=COLORS["background"])
        self.root.protocol("WM_DELETE_WINDOW", self.on_closing)
        self.root.bind("<Escape>", lambda _event: self.on_closing())
        self._set_initial_geometry()

        self.config = SundayConfig.load(BASE_DIR)
        self.status_file = str(self.config.status_file)
        self.event_file = str(self.config.event_file)
        self.commands_dir = self.config.commands_dir
        self.window_commands_dir = self.config.window_commands_dir
        self.hud_control_dir = self.config.hud_control_dir
        self.hud_error_file = self.config.hud_error_file
        self.settings_file = self.config.settings_path
        self.log_file = BASE_DIR / "logs" / "sunday-gui.log"
        self.hud_log_file = BASE_DIR / "logs" / "sunday-hud.log"
        self._prepare_runtime_paths()

        self.settings = self._load_settings()
        self.power_manager = PluginManager(BASE_DIR, start_scheduler=False)
        self.state = {
            "action": "offline",
            "label": "Offline",
            "provider": None,
            "model": None,
            "response_ms": None,
            "mic_level": 0.0,
            "mic_muted": False,
            "confirmation": None,
            "error": None,
        }
        self.process = None
        self.hud_process = None
        self.log_stream = None
        self.hud_log_stream = None
        self.event_offset = self._file_size(self.event_file)
        self.seen_messages = set()
        self.auto_scroll = True
        self.is_minimized = False
        self.drag_origin = None
        self.closing = False
        self.restart_after_exit = False
        self.command_sequence = 0
        self.outgoing_commands = queue.Queue()
        self._build_ui()
        self._load_history()
        threading.Thread(target=self._command_writer, daemon=True).start()
        self.start_assistant()
        self.start_hud()
        self._apply_always_on_top()
        self.root.after(100, self.poll_backend)
        self.root.after(150, self._animate)
        self.root.after(100, self._update_confirmation_countdown)
        if self.settings["start_minimized"] and not self.hud_fallback:
            self.root.after(200, self.toggle_minimize)

    def _set_initial_geometry(self):
        self.root.update_idletasks()
        screen_width = self.root.winfo_screenwidth()
        screen_height = self.root.winfo_screenheight()
        width = min(1100, max(760, screen_width - 40))
        height = min(740, max(520, screen_height - 80))
        self.root.geometry(f"{width}x{height}")
        self.root.minsize(min(760, width), min(520, height))

    def _prepare_runtime_paths(self):
        self.root_dir_env = {
            "SUNDAY_STATUS_FILE": self.status_file,
            "SUNDAY_EVENT_FILE": self.event_file,
            "SUNDAY_COMMANDS_DIR": str(self.commands_dir),
            "SUNDAY_WINDOW_COMMANDS_DIR": str(self.window_commands_dir),
            "SUNDAY_HUD_CONTROL_DIR": str(self.hud_control_dir),
            "SUNDAY_HUD_ERROR_FILE": str(self.hud_error_file),
            "SUNDAY_SETTINGS_FILE": str(self.settings_file),
        }
        self.commands_dir.mkdir(parents=True, exist_ok=True)
        self.window_commands_dir.mkdir(parents=True, exist_ok=True)
        self.hud_control_dir.mkdir(parents=True, exist_ok=True)
        self.log_file.parent.mkdir(parents=True, exist_ok=True)
        # Commands left over from a previous (crashed) session must not run now:
        # a stale "close_app" would shut the new session down immediately.
        for directory in (self.commands_dir, self.window_commands_dir, self.hud_control_dir):
            for stale in Path(directory).glob("*.json"):
                try:
                    stale.unlink()
                except OSError:
                    pass
        self.hud_fallback = False
        self.hud_error = None
        try:
            Path(self.status_file).write_text("", encoding="utf-8")
        except OSError as error:
            print(f"Could not initialize status file: {error}")

    @staticmethod
    def _file_size(path):
        try:
            return os.path.getsize(path)
        except OSError:
            return 0

    def _load_settings(self):
        try:
            return self.config.settings.to_dict()
        except (OSError, ValueError, TypeError) as error:
            print(f"Could not read Sunday settings: {error}")
            return dict(DEFAULT_SETTINGS)

    def _load_history(self):
        history_file = BASE_DIR / "chat_history.json"
        try:
            entries = json.loads(history_file.read_text(encoding="utf-8"))
        except FileNotFoundError:
            return
        except (OSError, ValueError, json.JSONDecodeError) as error:
            print(f"Could not load conversation history: {error}")
            return
        if not isinstance(entries, list):
            return
        for entry_index, entry in enumerate(entries):
            if not isinstance(entry, dict):
                continue
            timestamp = entry.get("timestamp", "")
            if entry.get("user_command"):
                message = event_message({
                    "action": entry.get("type", "idle"),
                    "user_command": entry["user_command"],
                })
                if message:
                    message["timestamp"] = str(timestamp)
                    message["command_id"] = (
                        entry.get("turn_id") or ("history", entry_index),
                        "user",
                    )
                    self._add_message(message)
            if entry.get("ai_response"):
                message = event_message({
                    "action": entry.get("type", "idle"),
                    "ai_response": entry["ai_response"],
                })
                if message:
                    message["timestamp"] = str(timestamp)
                    message["command_id"] = (
                        entry.get("turn_id") or ("history", entry_index),
                        "assistant",
                    )
                    self._add_message(message)

    def _build_ui(self):
        style = ttk.Style()
        style.theme_use("clam")
        style.configure(
            "Sunday.TFrame",
            background=COLORS["background"],
        )
        style.configure(
            "Sunday.TLabel",
            background=COLORS["background"],
            foreground=COLORS["text"],
            font=("Segoe UI", 10),
        )
        style.configure(
            "Title.TLabel",
            background=COLORS["background"],
            foreground=COLORS["green"],
            font=("Segoe UI", 19, "bold"),
        )
        style.configure(
            "State.TLabel",
            background=COLORS["background"],
            foreground=COLORS["cyan"],
            font=("Segoe UI", 13, "bold"),
        )
        style.configure(
            "Sunday.TButton",
            background=COLORS["panel"],
            foreground=COLORS["cyan"],
            padding=(10, 6),
            borderwidth=0,
        )
        style.map(
            "Sunday.TButton",
            background=[("active", "#214257"), ("disabled", COLORS["surface"])],
            foreground=[("disabled", COLORS["muted"])],
        )

        self.root.columnconfigure(0, weight=1)
        self.root.rowconfigure(0, weight=1)
        self.main_frame = ttk.Frame(self.root, style="Sunday.TFrame", padding=(14, 8))
        self.main_frame.grid(row=0, column=0, sticky="nsew")
        self.main_frame.columnconfigure(0, weight=1)
        self.main_frame.rowconfigure(2, weight=1)

        header = ttk.Frame(self.main_frame, style="Sunday.TFrame")
        header.grid(row=0, column=0, sticky="ew", pady=(0, 5))
        header.columnconfigure(0, weight=1)
        ttk.Label(header, text="S.U.N.D.A.Y.", style="Title.TLabel").grid(
            row=0, column=0, sticky="w"
        )
        ttk.Button(
            header, text="Powers", style="Sunday.TButton", command=self.open_powers
        ).grid(row=0, column=1, padx=(4, 0))
        ttk.Button(
            header, text="Settings", style="Sunday.TButton", command=self.open_settings
        ).grid(row=0, column=2, padx=(4, 0))
        ttk.Button(
            header, text="Mini", style="Sunday.TButton", command=self.toggle_minimize
        ).grid(row=0, column=3, padx=(4, 0))
        ttk.Button(
            header, text="×", style="Sunday.TButton", command=self.on_closing
        ).grid(row=0, column=4, padx=(4, 0))

        state_panel = ttk.Frame(
            self.main_frame, style="Sunday.TFrame", padding=(8, 2)
        )
        state_panel.grid(row=1, column=0, sticky="ew")
        state_panel.columnconfigure(1, weight=1)
        self.orb = tk.Canvas(
            state_panel, width=110, height=110,
            bg=COLORS["background"], highlightthickness=0,
        )
        self.orb.grid(row=0, column=0, rowspan=2, sticky="w", padx=(0, 14))
        info = ttk.Frame(state_panel, style="Sunday.TFrame")
        info.grid(row=0, column=1, sticky="nsew")
        info.columnconfigure(0, weight=1)
        self.status_label = ttk.Label(info, text="Starting…", style="State.TLabel")
        self.status_label.grid(row=0, column=0, sticky="w")
        self.mic_label = ttk.Label(info, text="Mic: off", style="Sunday.TLabel")
        self.mic_label.grid(row=0, column=1, sticky="e")
        self.mute_button = ttk.Button(
            info, text="Mute mic", style="Sunday.TButton", command=self.toggle_mic
        )
        self.mute_button.grid(row=0, column=2, sticky="e", padx=(8, 0))
        self.mic_meter = tk.Canvas(
            info, height=12, bg=COLORS["surface"], highlightthickness=0
        )
        self.mic_meter.grid(row=1, column=0, columnspan=2, sticky="ew", pady=(4, 3))
        self.provider_label = ttk.Label(
            info, text="Provider: waiting", style="Sunday.TLabel"
        )
        self.provider_label.grid(row=2, column=0, sticky="w", pady=(3, 0))
        self.response_label = ttk.Label(
            info, text="Last response: —", style="Sunday.TLabel"
        )
        self.response_label.grid(row=2, column=1, sticky="e", pady=(3, 0))
        self.speaking_text = ttk.Label(
            info, text="", style="Sunday.TLabel", wraplength=650
        )
        self.speaking_text.grid(row=3, column=0, columnspan=2, sticky="w", pady=(4, 0))
        self.confirmation_frame = tk.Frame(
            info, bg="#3b3426", padx=8, pady=5
        )
        self.confirmation_label = tk.Label(
            self.confirmation_frame, bg="#3b3426", fg="#f0d58b",
            font=("Segoe UI", 10, "bold"),
        )
        self.confirmation_label.pack(side=tk.LEFT, anchor="w")
        self.confirmation_frame.grid(row=4, column=0, columnspan=2, sticky="ew", pady=(5, 0))
        self.confirmation_frame.grid_remove()
        self.error_frame = tk.Frame(info, bg="#44272d", padx=8, pady=6)
        self.error_label = tk.Label(
            self.error_frame, bg="#44272d", fg="#ffc4c4",
            font=("Segoe UI", 10), wraplength=600, justify=tk.LEFT,
        )
        self.error_label.pack(side=tk.LEFT, fill=tk.X, expand=True)
        self.restart_button = ttk.Button(
            self.error_frame, text="Restart", style="Sunday.TButton",
            command=self.restart_assistant,
        )
        self.restart_button.pack(side=tk.RIGHT, padx=(8, 0))
        self.error_frame.grid(row=5, column=0, columnspan=2, sticky="ew", pady=(5, 0))
        self.error_frame.grid_remove()

        chat_panel = ttk.Frame(
            self.main_frame, style="Sunday.TFrame", padding=(0, 5, 0, 5)
        )
        chat_panel.grid(row=2, column=0, sticky="nsew")
        chat_panel.columnconfigure(0, weight=1)
        chat_panel.rowconfigure(0, weight=1)
        self.chat_canvas = tk.Canvas(
            chat_panel, bg=COLORS["surface"], highlightthickness=0
        )
        self.chat_canvas.grid(row=0, column=0, sticky="nsew")
        self.chat_scrollbar = ttk.Scrollbar(
            chat_panel, orient=tk.VERTICAL, command=self._scroll_chat
        )
        self.chat_scrollbar.grid(row=0, column=1, sticky="ns")
        self.chat_canvas.configure(yscrollcommand=self._chat_scrolled)
        self.messages_frame = tk.Frame(self.chat_canvas, bg=COLORS["surface"])
        self.messages_window = self.chat_canvas.create_window(
            (0, 0), window=self.messages_frame, anchor="nw"
        )
        self.messages_frame.bind("<Configure>", self._update_scroll_region)
        self.chat_canvas.bind("<Configure>", self._resize_messages)
        self.chat_canvas.bind_all("<MouseWheel>", self._mousewheel_scroll)
        self.chat_canvas.bind_all("<Button-4>", self._linux_scroll_up)
        self.chat_canvas.bind_all("<Button-5>", self._linux_scroll_down)

        input_panel = ttk.Frame(self.main_frame, style="Sunday.TFrame")
        input_panel.grid(row=3, column=0, sticky="ew", pady=(4, 4))
        input_panel.columnconfigure(0, weight=1)
        self.input = ttk.Entry(input_panel, font=("Segoe UI", 11))
        self.input.grid(row=0, column=0, sticky="ew", ipady=7)
        self.input.bind("<Return>", self.submit_text)
        ttk.Button(
            input_panel, text="Send", style="Sunday.TButton", command=self.submit_text
        ).grid(row=0, column=1, padx=(7, 0))

        controls = ttk.Frame(self.main_frame, style="Sunday.TFrame")
        controls.grid(row=4, column=0, sticky="ew", pady=(1, 0))
        for index in range(4):
            controls.columnconfigure(index, weight=1)
        self.activate_button = ttk.Button(
            controls, text="Activate once", style="Sunday.TButton",
            command=self.activate_once,
        )
        self.activate_button.grid(row=0, column=0, sticky="ew", padx=(0, 4))
        self.deactivate_button = ttk.Button(
            controls, text="Deactivate mic", style="Sunday.TButton",
            command=self.deactivate_mic,
        )
        self.deactivate_button.grid(row=0, column=1, sticky="ew", padx=4)
        self.stop_button = ttk.Button(
            controls, text="Stop speech", style="Sunday.TButton",
            command=lambda: self.send_backend_command({"type": "stop_speech"}),
        )
        self.stop_button.grid(row=0, column=2, sticky="ew", padx=4)
        self.clear_button = ttk.Button(
            controls, text="Clear log", style="Sunday.TButton", command=self.clear_history
        )
        self.clear_button.grid(row=0, column=3, sticky="ew", padx=(4, 0))

        self.mini_canvas = tk.Canvas(
            self.root, width=160, height=160, bg="black",
            highlightthickness=0, bd=0,
        )
        self.mini_canvas.bind("<Button-1>", self._start_drag)
        self.mini_canvas.bind("<B1-Motion>", self._drag_mini)
        self.mini_canvas.bind("<Double-Button-1>", self.toggle_minimize)
        self.mini_canvas.place_forget()
        self._refresh_status()

    def _update_scroll_region(self, _event=None):
        self.chat_canvas.configure(scrollregion=self.chat_canvas.bbox("all"))
        if self.auto_scroll:
            self.chat_canvas.after_idle(lambda: self.chat_canvas.yview_moveto(1.0))

    def _resize_messages(self, event):
        self.chat_canvas.itemconfigure(self.messages_window, width=event.width)

    def _chat_scrolled(self, first, last):
        self.chat_scrollbar.set(first, last)
        self.auto_scroll = float(last) >= 0.98

    def _scroll_chat(self, *args):
        self.chat_canvas.yview(*args)
        first, last = self.chat_canvas.yview()
        self.auto_scroll = last >= 0.98

    def _mousewheel_scroll(self, event):
        widget = self.root.winfo_containing(event.x_root, event.y_root)
        while widget is not None and widget is not self.chat_canvas:
            if widget is self.root:
                return
            widget = getattr(widget, "master", None)
        if widget is None:
            return
        self.chat_canvas.yview_scroll(int(-event.delta / 120), "units")
        self.auto_scroll = self.chat_canvas.yview()[1] >= 0.98

    def _linux_scroll_up(self, _event):
        self.chat_canvas.yview_scroll(-3, "units")
        self.auto_scroll = False

    def _linux_scroll_down(self, _event):
        self.chat_canvas.yview_scroll(3, "units")
        self.auto_scroll = self.chat_canvas.yview()[1] >= 0.98

    def _add_message(self, message):
        role = message["role"]
        text = message["text"]
        key = (message.get("command_id"), role, text)
        if key in self.seen_messages:
            return
        self.seen_messages.add(key)
        right_aligned = role == "user"
        if role == "user":
            bubble_color, text_color, label = COLORS["user_bubble"], "#b9f4ff", "You"
        elif role == "warning":
            bubble_color, text_color, label = "#302d25", COLORS["warning"], "Sunday · notice"
        else:
            bubble_color, text_color, label = COLORS["assistant_bubble"], COLORS["text"], "Sunday"
        row = tk.Frame(self.messages_frame, bg=COLORS["surface"])
        row.pack(fill=tk.X, padx=10, pady=5)
        bubble = tk.Frame(row, bg=bubble_color, padx=10, pady=7)
        bubble.pack(anchor="e" if right_aligned else "w")
        width = max(180, min(620, int(max(300, self.chat_canvas.winfo_width()) * 0.72)))
        tk.Label(
            bubble, text=label, bg=bubble_color, fg=COLORS["cyan"] if role != "warning" else text_color,
            font=("Segoe UI", 9, "bold"), anchor="w",
        ).pack(fill=tk.X)
        tk.Label(
            bubble, text=text, bg=bubble_color, fg=text_color,
            font=("Segoe UI", 10), wraplength=width, justify=tk.LEFT,
            anchor="w",
        ).pack(fill=tk.X, pady=(2, 2))
        tk.Label(
            bubble, text=message.get("timestamp", ""), bg=bubble_color,
            fg=COLORS["muted"], font=("Segoe UI", 8), anchor="e",
        ).pack(fill=tk.X)
        if self.auto_scroll:
            self.chat_canvas.after_idle(lambda: self.chat_canvas.yview_moveto(1.0))

    def _apply_event(self, event):
        message = event_message(event)
        if message is not None:
            message["command_id"] = (
                event.get("turn_id")
                or (event.get("session_id"), event.get("command_id")),
                message["role"],
            )
            self._add_message(message)
        if event.get("action") == "clear_history":
            self._clear_visible_messages()
        previous_error = self.state.get("error")
        self.state = reduce_status(self.state, event)
        if event.get("action") == "idle" and (
            event.get("ai_response") or ""
        ).startswith("Sunday assistant is now online"):
            self.state["error"] = None
        if self.state.get("error") != previous_error or self.state.get("error"):
            self._show_error(self.state["error"])
        if event.get("action") == "speaking":
            self.speaking_text.configure(text=event.get("ai_response") or "")
        elif event.get("action") in {"idle", "offline", "error"}:
            self.speaking_text.configure(text="")
        self._refresh_status()

    def _read_events(self):
        try:
            with open(self.event_file, "rb") as event_stream:
                event_stream.seek(self.event_offset)
                while True:
                    line = event_stream.readline()
                    if not line or not line.endswith(b"\n"):
                        break
                    self.event_offset += len(line)
                    try:
                        event = json.loads(line.decode("utf-8"))
                        self._apply_event(event)
                    except (UnicodeDecodeError, json.JSONDecodeError) as error:
                        print(f"Skipping invalid backend event: {error}")
        except FileNotFoundError:
            return
        except OSError as error:
            print(f"Could not read backend events: {error}")

    def _read_live_mic_state(self):
        try:
            data = json.loads(Path(self.status_file).read_text(encoding="utf-8"))
        except (OSError, ValueError, json.JSONDecodeError):
            return
        if not isinstance(data, dict):
            print("Ignoring malformed Sunday status snapshot.")
            return
        if data.get("mic_level") is not None:
            self.state["mic_level"] = data["mic_level"]
        if data.get("mic_muted") is not None:
            self.state["mic_muted"] = data["mic_muted"]
        self._refresh_status()

    def poll_backend(self):
        if self.closing:
            self._poll_close()
            return
        self._read_events()
        self._read_live_mic_state()
        self._read_window_commands()
        self._check_hud_process()
        if self.process is not None and self.process.poll() is not None:
            code = self.process.returncode
            self.process = None
            if self.restart_after_exit:
                self.restart_after_exit = False
                self.start_assistant()
            elif not self.closing:
                error = self.state.get("error") or (
                    f"Assistant process stopped (exit code {code})."
                )
                self.state = reduce_status(
                    self.state,
                    {
                        "action": "offline",
                        "error": error,
                    },
                )
                self.state["error"] = error
                self._publish_status_snapshot()
                self._show_error(self.state["error"])
                self._refresh_status()
        self.root.after(100, self.poll_backend)

    def _read_window_commands(self):
        for path in sorted(self.window_commands_dir.glob("*.json")):
            try:
                command = json.loads(path.read_text(encoding="utf-8"))
                path.unlink()
                if not isinstance(command, dict):
                    raise ValueError("Window command must be a JSON object.")
                action = command.get("action")
                if action == "show_mini":
                    if not self.is_minimized:
                        self.toggle_minimize()
                elif action == "show_hud":
                    self._show_hud()
                elif action == "close_app":
                    self.on_closing()
                elif action == "restart_assistant":
                    self.restart_assistant()
            except (OSError, ValueError, json.JSONDecodeError) as error:
                print(f"Could not process Sunday window command {path}: {error}")
                try:
                    path.unlink()
                except OSError:
                    pass

    def _check_hud_process(self):
        if self.hud_fallback or self.closing:
            return
        if self.hud_error_file.exists():
            try:
                payload = json.loads(self.hud_error_file.read_text(encoding="utf-8"))
                self.hud_error_file.unlink()
                self.hud_error = str(payload.get("error", "WebView startup failed."))
            except (OSError, ValueError, json.JSONDecodeError) as error:
                print(f"Could not read Sunday HUD startup error: {error}")
                self.hud_error = "The WebView HUD failed to start."
            if self.hud_process is not None and self.hud_process.poll() is None:
                stop_process(self.hud_process, timeout=0.2)
            self.hud_process = None
            self._activate_tk_fallback(self.hud_error)
            return
        if self.hud_process is not None and self.hud_process.poll() is not None:
            code = self.hud_process.returncode
            self.hud_process = None
            self._activate_tk_fallback(
                self.hud_error or f"The WebView HUD stopped unexpectedly (exit code {code})."
            )

    def _activate_tk_fallback(self, message):
        self.hud_fallback = True
        self.state = reduce_status(
            self.state,
            {"action": "error", "error": str(message)},
        )
        self.state["error"] = str(message)
        self._show_error(f"Web HUD unavailable; using the classic interface. {message}")
        if self.is_minimized:
            self._restore_mini_window()
        self.root.deiconify()
        self._refresh_status()

    def _send_hud_control(self, action):
        self.hud_control_dir.mkdir(parents=True, exist_ok=True)
        target = self.hud_control_dir / f"{time.time_ns():020d}-{uuid.uuid4().hex}.json"
        temporary = target.with_suffix(".tmp")
        temporary.write_text(json.dumps({"action": action}), encoding="utf-8")
        os.replace(temporary, target)

    def _show_hud(self):
        if self.hud_fallback or self.hud_process is None:
            if self.is_minimized:
                self._restore_mini_window()
            self.root.deiconify()
            return
        self._send_hud_control("show_hud")
        if self.is_minimized:
            self._restore_mini_window()
        self.root.withdraw()

    def _refresh_status(self):
        self.status_label.configure(text=self.state.get("label", "Ready"))
        mic_muted = bool(self.state.get("mic_muted"))
        mic_open = self.state.get("action") == "listening" and not mic_muted
        self.mic_label.configure(
            text="Mic: muted" if mic_muted else ("Mic: on" if mic_open else "Mic: off")
        )
        provider = self.state.get("provider")
        model = self.state.get("model")
        if provider and model:
            self.provider_label.configure(text=f"AI: {provider} / {model}")
        elif self.process and self.process.poll() is None:
            self.provider_label.configure(text="AI: ready")
        else:
            self.provider_label.configure(text="AI: unavailable")
        response_ms = self.state.get("response_ms")
        self.response_label.configure(
            text=f"Last response: {response_ms:.0f} ms"
            if isinstance(response_ms, (int, float))
            else "Last response: —"
        )
        self.mute_button.configure(text="Unmute mic" if mic_muted else "Mute mic")
        self.stop_button.configure(
            state=tk.NORMAL if self.state.get("action") == "speaking" else tk.DISABLED
        )
        self._draw_mic_meter()
        self._draw_orb()

    def _publish_status_snapshot(self):
        payload = {
            "action": self.state.get("action", "offline"),
            "timestamp": time.time(),
            "mode": self.state.get("mode"),
            "provider": self.state.get("provider"),
            "model": self.state.get("model"),
            "response_ms": self.state.get("response_ms"),
            "mic_level": self.state.get("mic_level"),
            "mic_muted": self.state.get("mic_muted"),
            "error": self.state.get("error"),
            "confirmation": self.state.get("confirmation"),
        }
        target = Path(self.status_file)
        temporary = target.with_suffix(".tmp")
        try:
            temporary.write_text(json.dumps(payload), encoding="utf-8")
            os.replace(temporary, target)
        except OSError as error:
            print(f"Could not publish Sunday status: {error}")

    def _draw_mic_meter(self):
        self.mic_meter.delete("all")
        width = max(1, self.mic_meter.winfo_width())
        height = max(1, self.mic_meter.winfo_height())
        level = max(0.0, min(1.0, float(self.state.get("mic_level", 0.0) or 0.0)))
        color = COLORS["green"] if not self.state.get("mic_muted") else COLORS["muted"]
        self.mic_meter.create_rectangle(
            0, 0, width * level, height, fill=color, outline=""
        )

    def _state_color(self):
        action = self.state.get("action")
        return {
            "listening": COLORS["green"],
            "recognizing": "#ffac4a",
            "thinking": "#ffd166",
            "processing": "#ffd166",
            "speaking": "#438bff",
            "confirmation": "#d7b765",
            "error": "#ff656d",
            "offline": "#566273",
            "idle": COLORS["cyan"],
        }.get(action, COLORS["muted"])

    @staticmethod
    def _faded(color, alpha):
        color = color.lstrip("#")
        r, g, b = (int(color[i:i + 2], 16) for i in (0, 2, 4))
        return f"#{int(r * alpha):02x}{int(g * alpha):02x}{int(b * alpha):02x}"

    def _draw_mini_orb(self):
        """Classic floating mini orb (from the original Sunday GUI), driven by live state."""
        canvas = self.mini_canvas
        if canvas is None or not canvas.winfo_exists():
            return
        canvas.delete("all")
        now = time.time()
        cx = cy = 80
        action = self.state.get("action")
        speaking = action == "speaking"
        listening = action in {"listening", "recognizing"}
        if speaking:
            main, ring, glow = "#0040ff", "#4080ff", "#2060ff"  # blue
        elif listening:
            main, ring, glow = "#ff0040", "#ff4080", "#ff2060"  # red
        elif action in {"offline", "error"}:
            main, ring, glow = "#ffd700", "#ffe55c", "#ffd733"  # gold
        else:
            main, ring, glow = "#00ff88", "#40ffaa", "#20ff99"  # green
        active = speaking or listening or action in {"thinking", "processing"}
        offset = 0.0
        if speaking or listening:
            wave_speed = 35 if speaking else 20
            for i in range(10 if speaking else 6):
                phase = (now * wave_speed + i * 0.8) % (2 * math.pi)
                wave_radius = 25 + (phase / (2 * math.pi)) * 70
                alpha = max(0.1, 0.9 - phase / (2 * math.pi))
                if wave_radius < 70:
                    if speaking:
                        wave_radius += math.sin(now * 40 + i) * 3
                        width = max(2, int(6 * alpha))
                    else:
                        width = max(1, int(4 * alpha))
                    canvas.create_oval(
                        cx - wave_radius, cy - wave_radius, cx + wave_radius, cy + wave_radius,
                        outline=self._faded(main, alpha), width=width,
                    )
            if speaking:
                offset = math.sin(now * 25) * 2
                pulse = 2 + abs(math.sin(now * 20)) * 2
                for n in range(3):
                    r = 38 + n * 5 + pulse
                    if r < 65:
                        canvas.create_oval(
                            cx - r, cy - r, cx + r, cy + r,
                            outline=self._faded(main, 0.7 - n * 0.2), width=2,
                        )
        elif action in {"thinking", "processing"}:
            canvas.create_arc(
                cx - 45, cy - 45, cx + 45, cy + 45,
                start=(now * 240) % 360, extent=115, style=tk.ARC, outline=ring, width=3,
            )
        bx, by = cx + offset, cy + offset * 0.3
        g = 45 + (4 if active else 0)
        canvas.create_oval(bx - g, by - g, bx + g, by + g, outline=self._faded(glow, 0.3), width=1)
        canvas.create_oval(bx - 38, by - 38, bx + 38, by + 38, outline=ring, width=2)
        canvas.create_oval(bx - 30, by - 30, bx + 30, by + 30, fill=main, outline="white", width=2)
        canvas.create_oval(bx - 25, by - 25, bx + 25, by + 25, outline="white", width=1)
        canvas.create_text(bx, by - 2, text="SUN", fill="white", font=("Orbitron", 8, "bold"))
        dot = 3 if active else 2
        canvas.create_oval(bx - dot, by + 8 - dot, bx + dot, by + 8 + dot, fill="white", outline="")

    def _draw_orb(self):
        if self.is_minimized:
            self._draw_mini_orb()
            return
        canvas = self.orb
        if canvas is None or not canvas.winfo_exists():
            return
        canvas.delete("all")
        width = max(1, canvas.winfo_width())
        height = max(1, canvas.winfo_height())
        center_x, center_y = width / 2, height / 2
        radius = min(width, height) * (0.25 if self.is_minimized else 0.30)
        color = self._state_color()
        action = self.state.get("action")
        if action == "listening":
            level = max(0.0, min(1.0, float(self.state.get("mic_level", 0.0) or 0.0)))
            halo = radius + 7 + level * 14
            canvas.create_oval(
                center_x - halo, center_y - halo,
                center_x + halo, center_y + halo,
                outline=color, width=2,
            )
        elif action in {"thinking", "processing"}:
            phase = (time.monotonic() * 240) % 360
            canvas.create_arc(
                center_x - radius - 14, center_y - radius - 14,
                center_x + radius + 14, center_y + radius + 14,
                start=phase, extent=115, style=tk.ARC, outline=color, width=3,
            )
        elif action == "speaking":
            pulse = 3 + abs(__import__("math").sin(time.monotonic() * 6)) * 7
            canvas.create_oval(
                center_x - radius - pulse, center_y - radius - pulse,
                center_x + radius + pulse, center_y + radius + pulse,
                outline=color, width=2,
            )
        canvas.create_oval(
            center_x - radius, center_y - radius,
            center_x + radius, center_y + radius,
            fill=COLORS["surface"], outline=color, width=3,
        )
        canvas.create_text(
            center_x, center_y, text="SUN", fill=COLORS["text"],
            font=("Segoe UI", 11 if not self.is_minimized else 9, "bold"),
        )

    def _animate(self):
        if not self.closing:
            self._draw_orb()
            fast = self.is_minimized and self.state.get("action") in {
                "speaking", "listening", "recognizing", "thinking", "processing"
            }
            self.root.after(30 if fast else 150, self._animate)

    def _show_error(self, message):
        if message:
            self.error_label.configure(text=str(message))
            self.error_frame.grid()
        else:
            self.error_frame.grid_remove()

    def _create_command_file(self, command):
        self.command_sequence += 1
        name = f"{time.time_ns():020d}-{self.command_sequence:06d}-{uuid.uuid4().hex}.json"
        target = self.commands_dir / name
        temporary = target.with_suffix(".tmp")
        temporary.write_text(json.dumps(command), encoding="utf-8")
        os.replace(temporary, target)

    def _command_writer(self):
        while True:
            command = self.outgoing_commands.get()
            try:
                if command is None:
                    return
                if command.get("type") == "settings":
                    temporary = self.settings_file.with_suffix(".tmp")
                    temporary.write_text(
                        json.dumps(command["settings"], indent=2), encoding="utf-8"
                    )
                    os.replace(temporary, self.settings_file)
                self._create_command_file(command)
            except OSError as error:
                print(f"Could not send GUI command: {error}")
            finally:
                self.outgoing_commands.task_done()

    def send_backend_command(self, command):
        if not self.closing:
            self.outgoing_commands.put(command)

    def submit_text(self, _event=None):
        text = self.input.get().strip()
        if not text:
            return "break"
        self.input.delete(0, tk.END)
        self.send_backend_command({"type": "send", "text": text})
        return "break"

    def activate_once(self):
        self.send_backend_command({"type": "mute_mic", "muted": False})
        self.send_backend_command({"type": "activate_once"})

    def deactivate_mic(self):
        self.send_backend_command({"type": "mute_mic", "muted": True})

    def toggle_mic(self):
        self.send_backend_command({
            "type": "mute_mic",
            "muted": not bool(self.state.get("mic_muted")),
        })

    def clear_history(self):
        self._clear_visible_messages()
        self.send_backend_command({"type": "clear_history"})

    def _clear_visible_messages(self):
        for child in self.messages_frame.winfo_children():
            child.destroy()
        self.seen_messages.clear()
        self.chat_canvas.yview_moveto(0)

    def open_powers(self):
        self.power_manager.reload()
        window = tk.Toplevel(self.root)
        window.title("Sunday Powers")
        window.configure(bg=COLORS["background"])
        window.geometry("960x680")
        window.minsize(760, 500)
        window.transient(self.root)

        frame = ttk.Frame(window, style="Sunday.TFrame", padding=12)
        frame.pack(fill=tk.BOTH, expand=True)
        header = ttk.Frame(frame, style="Sunday.TFrame")
        header.pack(fill=tk.X)
        ttk.Label(header, text="Sunday Powers", style="Title.TLabel").pack(side=tk.LEFT)
        killed = tk.BooleanVar(value=self.power_manager.registry.kill_switch)
        ttk.Checkbutton(
            header,
            text="Disable all powers",
            variable=killed,
            command=lambda: self._set_plugin_kill_switch(killed.get(), refresh),
        ).pack(side=tk.RIGHT, padx=4)
        ttk.Button(
            header, text="Reload plugins", style="Sunday.TButton",
            command=lambda: (self.power_manager.reload(), self._reload_backend_plugins(), refresh()),
        ).pack(side=tk.RIGHT, padx=4)

        notebook = ttk.Notebook(frame)
        notebook.pack(fill=tk.BOTH, expand=True, pady=(10, 0))
        installed = ttk.Frame(notebook)
        catalog = ttk.Frame(notebook)
        activity = ttk.Frame(notebook)
        notebook.add(installed, text="Installed")
        notebook.add(catalog, text="Catalog")
        notebook.add(activity, text="Activity")

        installed.columnconfigure(0, weight=1)
        installed.rowconfigure(0, weight=1)
        columns = ("agent", "enabled", "category", "version", "health", "list_ids")
        tree = ttk.Treeview(installed, columns=columns, show="tree headings", height=12)
        tree.heading("#0", text="Plugin")
        for column, title in zip(
            columns,
            ("Agent", "Enabled (click box)", "Category", "Version", "Health", "List IDs"),
        ):
            tree.heading(column, text=title)
        tree.column("#0", width=150)
        tree.column("agent", width=90)
        tree.column("enabled", width=115, anchor=tk.CENTER)
        tree.column("category", width=220)
        tree.column("version", width=80)
        tree.column("health", width=160)
        tree.column("list_ids", width=150)
        tree.grid(row=0, column=0, columnspan=4, sticky="nsew")
        details = tk.Text(
            installed, height=5, wrap=tk.WORD, bg=COLORS["surface"],
            fg=COLORS["text"], relief=tk.FLAT, insertbackground=COLORS["cyan"],
        )
        details.grid(row=1, column=0, columnspan=4, sticky="ew", pady=(8, 4))

        def selected_plugin():
            selection = tree.selection()
            return selection[0] if selection else None

        def selected_entry():
            plugin_id = selected_plugin()
            return self.power_manager.plugins.get(plugin_id) if plugin_id else None

        def show_selected(_event=None):
            entry = selected_entry()
            details.delete("1.0", tk.END)
            if entry is None:
                return
            manifest = entry["manifest"]
            details.insert(
                tk.END,
                f"{manifest.description}\nPermissions: "
                f"{', '.join(manifest.permissions) or 'none'}\nExamples: "
                f"{' / '.join(manifest.examples) or 'none'}",
            )

        tree.bind("<<TreeviewSelect>>", show_selected)

        def toggle_tree_checkbox(event):
            if (
                tree.identify("region", event.x, event.y) != "cell"
                or tree.identify_column(event.x) != "#2"
            ):
                return
            plugin_id = tree.identify_row(event.y)
            entry = self.power_manager.plugins.get(plugin_id)
            if entry is None:
                return "break"
            enabled = not entry["enabled"]
            self.power_manager.set_enabled(plugin_id, enabled)
            self.send_backend_command({
                "type": "set_plugin_enabled",
                "plugin_id": plugin_id,
                "enabled": enabled,
            })
            refresh()
            return "break"

        tree.bind("<Button-1>", toggle_tree_checkbox)

        def refresh():
            for item in tree.get_children():
                tree.delete(item)
            snapshot = self.power_manager.snapshot()
            killed.set(snapshot["kill_switch"])
            for plugin in snapshot["plugins"]:
                manifest = plugin["manifest"]
                tree.insert(
                    "", tk.END, iid=manifest["id"], text=manifest["name"],
                    values=(
                        self.power_manager.agents.get(
                            manifest.get("agent", "sunday"), {}
                        ).get("name", "Sunday"),
                        "[x] ON" if plugin["enabled"] else "[ ] OFF",
                        manifest["category"], manifest["version"],
                        f'{plugin["health"]["status"]}: {plugin["health"]["message"]}',
                        ", ".join(manifest["list_ids"]),
                    ),
                )
            populate_catalog()
            populate_activity()

        def selected_enable():
            plugin_id = selected_plugin()
            if not plugin_id:
                return
            entry = self.power_manager.plugins[plugin_id]
            enabled = not entry["enabled"]
            self.power_manager.set_enabled(plugin_id, enabled)
            self.send_backend_command({
                "type": "set_plugin_enabled",
                "plugin_id": plugin_id,
                "enabled": enabled,
            })
            refresh()

        def test_health():
            plugin_id = selected_plugin()
            if not plugin_id:
                return
            result = self.power_manager.health_check(plugin_id)
            from tkinter import messagebox
            messagebox.showinfo("Plugin health", f'{result["status"]}: {result["message"]}', parent=window)
            self._reload_backend_plugins()
            refresh()

        def edit_settings():
            entry = selected_entry()
            if entry is None:
                return
            manifest = entry["manifest"]
            settings = self.power_manager.config.settings.plugin_settings.get(
                manifest.id, {}
            )
            if not manifest.settings:
                return
            dialog = tk.Toplevel(window)
            dialog.title(f"{manifest.name} settings")
            dialog.configure(bg=COLORS["background"])
            dialog.transient(window)
            controls = {}
            body = ttk.Frame(dialog, style="Sunday.TFrame", padding=14)
            body.pack(fill=tk.BOTH, expand=True)
            for setting in manifest.settings:
                key = setting["key"]
                value = settings.get(key, setting["default"])
                ttk.Label(body, text=setting["label"], style="Sunday.TLabel").pack(anchor="w")
                if setting["type"] == "boolean":
                    variable = tk.BooleanVar(value=bool(value))
                    ttk.Checkbutton(body, text="Enabled", variable=variable).pack(anchor="w", pady=(0, 8))
                else:
                    variable = tk.StringVar(value=str(value))
                    ttk.Entry(body, textvariable=variable).pack(fill=tk.X, pady=(2, 8))
                controls[key] = (setting["type"], variable)

            def save_plugin_settings():
                values = {}
                try:
                    for key, (kind, variable) in controls.items():
                        raw = variable.get()
                        values[key] = (
                            raw if kind == "string" else
                            int(raw) if kind == "integer" else
                            float(raw) if kind == "number" else bool(raw)
                        )
                    self.power_manager.set_plugin_settings(manifest.id, values)
                    self._reload_backend_plugins()
                    refresh()
                    dialog.destroy()
                except (TypeError, ValueError, OSError) as error:
                    from tkinter import messagebox
                    messagebox.showerror("Invalid setting", str(error), parent=dialog)

            ttk.Button(
                body, text="Save settings", style="Sunday.TButton",
                command=save_plugin_settings,
            ).pack(anchor="e", pady=(6, 0))

        action_row = ttk.Frame(installed, style="Sunday.TFrame")
        action_row.grid(row=2, column=0, columnspan=4, sticky="ew")
        ttk.Button(
            action_row, text="Enable / disable selected", style="Sunday.TButton",
            command=selected_enable,
        ).pack(side=tk.LEFT, padx=(0, 6))
        ttk.Button(
            action_row, text="Settings", style="Sunday.TButton",
            command=edit_settings,
        ).pack(side=tk.LEFT, padx=6)
        ttk.Button(
            action_row, text="Test health", style="Sunday.TButton",
            command=test_health,
        ).pack(side=tk.LEFT, padx=6)

        catalog.columnconfigure(0, weight=1)
        catalog.rowconfigure(1, weight=1)
        search = tk.StringVar()
        section = tk.StringVar(value="")
        status_filter = tk.StringVar(value="")
        filters = ttk.Frame(catalog)
        filters.grid(row=0, column=0, sticky="ew", pady=(4, 8))
        ttk.Entry(filters, textvariable=search).pack(side=tk.LEFT, fill=tk.X, expand=True, padx=3)
        sections = [""] + sorted(self.power_manager.catalog()["coverage"]["sections"])
        ttk.Combobox(
            filters, textvariable=section, values=sections, state="readonly", width=32
        ).pack(side=tk.LEFT, padx=3)
        ttk.Combobox(
            filters, textvariable=status_filter,
            values=["", "planned", "enabled", "disabled", "error"],
            state="readonly", width=14,
        ).pack(side=tk.LEFT, padx=3)
        catalog_tree = ttk.Treeview(
            catalog, columns=("title", "section", "status", "plugin"),
            show="headings", height=20,
        )
        for key, title, width in (
            ("title", "Capability", 240), ("section", "Section", 230),
            ("status", "Status", 90), ("plugin", "Plugin", 120),
        ):
            catalog_tree.heading(key, text=title)
            catalog_tree.column(key, width=width)
        catalog_tree.grid(row=1, column=0, sticky="nsew")
        catalog_scroll = ttk.Scrollbar(
            catalog, orient=tk.VERTICAL, command=catalog_tree.yview
        )
        catalog_scroll.grid(row=1, column=1, sticky="ns")
        catalog_tree.configure(yscrollcommand=catalog_scroll.set)
        coverage_label = ttk.Label(catalog, style="Sunday.TLabel")
        coverage_label.grid(row=2, column=0, sticky="w", pady=(5, 0))

        def populate_catalog(*_args):
            if not window.winfo_exists():
                return
            result = self.power_manager.catalog(
                query=search.get(), section=section.get(), status=status_filter.get()
            )
            catalog_tree.delete(*catalog_tree.get_children())
            for item in result["items"]:
                catalog_tree.insert(
                    "", tk.END, iid=item["id"],
                    values=(item["title"], item["section"], item["status"], item["plugin_id"] or "—"),
                )
            coverage_label.configure(
                text=(
                    f'{result["coverage"]["covered"]} / {result["coverage"]["total"]} '
                    f'capabilities covered · {result["coverage"]["enabled"]} enabled'
                )
            )

        search.trace_add("write", populate_catalog)
        section.trace_add("write", populate_catalog)
        status_filter.trace_add("write", populate_catalog)

        activity.columnconfigure(0, weight=1)
        activity.rowconfigure(0, weight=1)
        activity_tree = ttk.Treeview(
            activity, columns=("time", "plugin", "tool", "result", "confirmation"),
            show="headings",
        )
        for key, title, width in (
            ("time", "Time", 180), ("plugin", "Plugin", 120),
            ("tool", "Tool", 180), ("result", "Result", 100),
            ("confirmation", "Confirmation", 130),
        ):
            activity_tree.heading(key, text=title)
            activity_tree.column(key, width=width)
        activity_tree.grid(row=0, column=0, sticky="nsew")

        def populate_activity():
            activity_tree.delete(*activity_tree.get_children())
            for index, item in enumerate(reversed(self.power_manager.registry.activity[-200:])):
                activity_tree.insert(
                    "", tk.END, iid=f"activity-{index}",
                    values=(
                        item.get("timestamp", "—"), item.get("plugin_id", "—"),
                        item.get("tool", "—"), item.get("result", "—"),
                        "used" if item.get("confirmation_used") else "not used",
                    ),
                )

        refresh()

    def _reload_backend_plugins(self):
        self.send_backend_command({"type": "reload_plugins"})

    def _set_plugin_kill_switch(self, disabled, refresh):
        self.power_manager.set_kill_switch(disabled)
        self._reload_backend_plugins()
        refresh()

    def open_settings(self):
        window = tk.Toplevel(self.root)
        window.title("Sunday Settings")
        window.configure(bg=COLORS["background"])
        window.transient(self.root)
        window.resizable(False, False)
        frame = ttk.Frame(window, style="Sunday.TFrame", padding=18)
        frame.pack(fill=tk.BOTH, expand=True)
        wake_value = tk.DoubleVar(value=self.settings["wake_word_threshold"])
        speed_value = tk.IntVar(value=self.settings["voice_speed"])
        chime_value = tk.BooleanVar(value=self.settings["chime_enabled"])
        top_value = tk.BooleanVar(value=self.settings["always_on_top"])
        mini_value = tk.BooleanVar(value=self.settings["start_minimized"])
        motion_value = tk.BooleanVar(value=self.settings["reduced_motion"])
        mic_device_value = tk.StringVar(value=self.settings.get("mic_device") or "")

        ttk.Label(frame, text="Wake-word sensitivity (0.10 - 0.80)", style="Sunday.TLabel").pack(anchor="w")
        ttk.Scale(
            frame, from_=0.10, to=0.80, variable=wake_value, orient=tk.HORIZONTAL,
            length=300,
        ).pack(fill=tk.X, pady=(2, 12))
        ttk.Label(frame, text="Voice speed", style="Sunday.TLabel").pack(anchor="w")
        ttk.Scale(
            frame, from_=80, to=300, variable=speed_value, orient=tk.HORIZONTAL,
            length=300,
        ).pack(fill=tk.X, pady=(2, 12))
        ttk.Label(
            frame,
            text="Microphone device (blank=auto, PyAudio index, or name)",
            style="Sunday.TLabel",
        ).pack(anchor="w")
        ttk.Entry(frame, textvariable=mic_device_value, width=42).pack(
            fill=tk.X, pady=(2, 12)
        )
        for label, variable in (
            ("Play acknowledgement chime", chime_value),
            ("Always on top", top_value),
            ("Start minimized next time", mini_value),
            ("Reduced motion", motion_value),
        ):
            ttk.Checkbutton(frame, text=label, variable=variable).pack(anchor="w", pady=3)

        def save():
            clamped_threshold, was_clamped, warning = clamp_wake_word_threshold(
                wake_value.get()
            )
            if was_clamped and warning:
                from tkinter import messagebox

                messagebox.showwarning("Wake-word threshold adjusted", warning, parent=window)
            self.settings = {
                **self.settings,
                "wake_word_threshold": clamped_threshold,
                "voice_speed": max(80, min(300, int(speed_value.get()))),
                "chime_enabled": chime_value.get(),
                "always_on_top": top_value.get(),
                "start_minimized": mini_value.get(),
                "reduced_motion": motion_value.get(),
                "mic_device": mic_device_value.get().strip() or None,
            }
            self._apply_always_on_top()
            self.send_backend_command({
                "type": "settings",
                "settings": self.settings,
            })
            window.destroy()

        ttk.Button(
            frame, text="Save settings", style="Sunday.TButton", command=save
        ).pack(anchor="e", pady=(15, 0))

    def _apply_always_on_top(self):
        try:
            self.root.attributes("-topmost", self.settings["always_on_top"])
        except tk.TclError as error:
            print(f"Could not update always-on-top setting: {error}")

    def _update_confirmation_countdown(self):
        confirmation = self.state.get("confirmation")
        if confirmation:
            remaining = max(0, int(confirmation.get("expires_at", 0) - time.time()))
            if remaining:
                self.confirmation_label.configure(
                    text=f"Say “yes” aloud to {confirmation.get('action', 'confirm')} · {remaining}s"
                )
                self.confirmation_frame.grid()
            else:
                self.confirmation_frame.grid_remove()
        else:
            self.confirmation_frame.grid_remove()
        if not self.closing:
            self.root.after(100, self._update_confirmation_countdown)

    def start_assistant(self):
        if self.process is not None and self.process.poll() is None:
            return
        if self.log_stream is not None:
            self.log_stream.close()
            self.log_stream = None
        self.state["error"] = None
        self._show_error(None)
        environment = os.environ.copy()
        environment.update(self.root_dir_env)
        try:
            self.log_stream = open(self.log_file, "a", encoding="utf-8")
            options = {}
            if sys.platform == "win32":
                options["creationflags"] = subprocess.CREATE_NO_WINDOW
            self.process = start_process(
                [sys.executable, str(BASE_DIR / "assistant1.py")],
                cwd=str(BASE_DIR),
                env=environment,
                stdout=self.log_stream,
                stderr=subprocess.STDOUT,
                **options,
            )
            self.state["action"] = "idle"
            self.state["label"] = "Starting"
            self._refresh_status()
            self.send_backend_command({
                "type": "settings",
                "settings": self.settings,
            })
        except OSError as error:
            self.process = None
            if self.log_stream is not None:
                self.log_stream.close()
                self.log_stream = None
            self.state = reduce_status(
                self.state, {"action": "error", "error": f"Could not start assistant: {error}"}
            )
            self._show_error(self.state["error"])
            self._publish_status_snapshot()
            self._refresh_status()

    def start_hud(self):
        if self.hud_process is not None and self.hud_process.poll() is None:
            return
        try:
            self.hud_error_file.unlink(missing_ok=True)
            environment = os.environ.copy()
            environment.update(self.root_dir_env)
            options = {}
            if sys.platform == "win32":
                options["creationflags"] = subprocess.CREATE_NO_WINDOW
            self.hud_log_stream = open(self.hud_log_file, "a", encoding="utf-8")
            command = [sys.executable, str(BASE_DIR / "hud.py")]
            if self.process is not None:
                command.extend(("--assistant-pid", str(self.process.pid)))
            screen_width = self.root.winfo_screenwidth()
            screen_height = self.root.winfo_screenheight()
            command.extend((
                "--width",
                str(min(1440, max(760, screen_width - 40))),
                "--height",
                str(min(900, max(500, screen_height - 80))),
            ))
            if self.settings["start_minimized"]:
                command.append("--hidden")
            self.hud_process = start_process(
                command,
                cwd=str(BASE_DIR),
                env=environment,
                stdout=self.hud_log_stream,
                stderr=subprocess.STDOUT,
                **options,
            )
            if not self.settings["start_minimized"]:
                self.root.withdraw()
        except OSError as error:
            if self.hud_log_stream is not None:
                self.hud_log_stream.close()
                self.hud_log_stream = None
            self._activate_tk_fallback(f"Could not launch WebView HUD: {error}")

    def restart_assistant(self):
        if self.process is not None and self.process.poll() is None:
            self.restart_after_exit = True
            self.send_backend_command({"type": "stop_speech"})
            self.send_backend_command({"type": "shutdown"})
            return
        self.start_assistant()

    def toggle_minimize(self, _event=None):
        if not self.is_minimized:
            self.is_minimized = True
            self.saved_geometry = self.root.geometry()
            self.main_frame.grid_remove()
            self.root.overrideredirect(True)
            self.root.configure(bg="black")
            try:
                self.root.wm_attributes("-transparentcolor", "black")  # Windows only
            except tk.TclError:
                pass
            self.root.attributes("-topmost", True)
            screen_width = self.root.winfo_screenwidth()
            self.root.geometry(f"160x160+{screen_width - 170}+10")
            self.mini_canvas.place(x=0, y=0)
            self.root.deiconify()
            self._draw_orb()
        else:
            self._restore_mini_window()
            if not self.hud_fallback and self.hud_process is not None:
                self._send_hud_control("show_hud")
                self.root.withdraw()
            else:
                self.root.deiconify()

    def _restore_mini_window(self):
        self.is_minimized = False
        self.mini_canvas.place_forget()
        try:
            self.root.wm_attributes("-transparentcolor", "")
        except tk.TclError:
            pass
        self.root.configure(bg=COLORS["background"])
        self.root.overrideredirect(False)
        if getattr(self, "saved_geometry", None):
            self.root.geometry(self.saved_geometry)
        self._apply_always_on_top()
        self.main_frame.grid()
        self._draw_orb()

    def _start_drag(self, event):
        self.drag_origin = (event.x_root, event.y_root, self.root.winfo_x(), self.root.winfo_y())

    def _drag_mini(self, event):
        if self.drag_origin is None:
            return
        start_x, start_y, window_x, window_y = self.drag_origin
        self.root.geometry(
            f"+{window_x + event.x_root - start_x}+{window_y + event.y_root - start_y}"
        )

    def on_closing(self):
        if self.closing:
            return
        self.closing = True
        if self.hud_process is not None and self.hud_process.poll() is None:
            try:
                self._send_hud_control("close_hud")
            except OSError as error:
                print(f"Could not close Sunday HUD cleanly: {error}")
        if self.process is not None and self.process.poll() is None:
            self.outgoing_commands.put({"type": "stop_speech"})
            self.outgoing_commands.put({"type": "shutdown"})
            self._poll_close()
        else:
            self._destroy()

    def _poll_close(self):
        if self.process is None or self.process.poll() is not None:
            self._destroy()
            return
        if self.outgoing_commands.unfinished_tasks == 0 and not hasattr(self, "_close_started_at"):
            self._close_started_at = time.monotonic()
        if (
            hasattr(self, "_close_started_at")
            and time.monotonic() - self._close_started_at > 15
            and self.process.poll() is None
        ):
            stop_process(self.process, timeout=0.1)
            self.root.after(500, self._poll_close)
            return
        self.root.after(100, self._poll_close)

    def _destroy(self):
        if self.process is not None and self.process.poll() is not None:
            self.process = None
        if self.hud_process is not None:
            stop_process(self.hud_process, timeout=1.0)
            self.hud_process = None
        if self.power_manager is not None:
            self.power_manager.close()
            self.power_manager = None
        try:
            self.root.destroy()
        except tk.TclError:
            pass
        if self.log_stream is not None:
            self.log_stream.close()
        if self.hud_log_stream is not None:
            self.hud_log_stream.close()


def main():
    root = tk.Tk()
    SundayDashboard(root)
    root.mainloop()


if __name__ == "__main__":
    main()
