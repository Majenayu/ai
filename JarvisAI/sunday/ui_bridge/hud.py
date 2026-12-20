"""Local file bridge and process helpers for the Sunday HUD."""

import json
import math
import os
from pathlib import Path
import re
import subprocess
import threading
import time
import uuid

from sunday.config import SundayConfig, SundaySettings, clamp_wake_word_threshold
from sunday.plugins.loader import PluginManager


DEFAULT_SETTINGS = SundaySettings().to_dict()


def start_process(command, popen=None, **kwargs):
    """Start a child process through an injectable Popen factory."""
    factory = popen or subprocess.Popen
    return factory(command, **kwargs)


def stop_process(process, timeout=3.0):
    """Stop a child, escalating only when graceful termination times out."""
    if process is None or process.poll() is not None:
        return
    process.terminate()
    try:
        process.wait(timeout=timeout)
    except subprocess.TimeoutExpired:
        process.kill()
        process.wait()


class HudBridge:
    def __init__(
        self,
        base_dir,
        assistant_pid=None,
        events_path=None,
        status_path=None,
        commands_dir=None,
        window_commands_dir=None,
        hud_control_dir=None,
        settings_path=None,
        plugin_dir=None,
        start_at_end=True,
        demo=False,
        demo_state=None,
    ):
        self.base_dir = Path(base_dir)
        self.events_path = Path(events_path or self.base_dir / "sunday_events.jsonl")
        self.status_path = Path(status_path or self.base_dir / "sunday_status.json")
        self.commands_dir = Path(commands_dir or self.base_dir / "sunday_commands")
        self.window_commands_dir = Path(
            window_commands_dir or self.base_dir / "sunday_window_commands"
        )
        self.hud_control_dir = Path(
            hud_control_dir or self.base_dir / "sunday_hud_control"
        )
        self.settings_path = Path(settings_path or self.base_dir / "sunday_settings.json")
        self.plugin_dir = Path(plugin_dir) if plugin_dir is not None else None
        self.history_path = self.base_dir / "chat_history.json"
        self.assistant_pid = assistant_pid
        self.demo = bool(demo)
        self.demo_state = demo_state
        self.window = None
        self._demo_started = time.monotonic()
        self._demo_stage = None
        self._lock = threading.Lock()
        self._sequence = 0
        try:
            self.event_offset = self.events_path.stat().st_size if start_at_end else 0
        except OSError:
            self.event_offset = 0
        self._metrics_updated = 0.0
        self._metrics = {"cpu_percent": None, "memory_percent": None}
        self._power_manager = None
        self._power_settings_mtime = None
        self._power_activity_mtime = None

    def _current_settings_mtime(self):
        try:
            return self.settings_path.stat().st_mtime_ns
        except OSError:
            return None

    def _powers(self):
        if self._power_manager is None:
            self._power_manager = PluginManager(
                self.base_dir,
                plugin_dir=self.plugin_dir,
                start_scheduler=False,
            )
            self._power_settings_mtime = self._current_settings_mtime()
            self._power_activity_mtime = self._current_activity_mtime()
        else:
            current_mtime = self._current_settings_mtime()
            if current_mtime != self._power_settings_mtime:
                self._power_manager.reload()
                self._power_settings_mtime = current_mtime
        return self._power_manager

    def _current_activity_mtime(self):
        if self._power_manager is None:
            return None
        try:
            return self._power_manager.activity_path.stat().st_mtime_ns
        except OSError:
            return None

    def _refresh_power_activity(self):
        manager = self._power_manager
        if manager is None:
            return None
        current_mtime = self._current_activity_mtime()
        if current_mtime == self._power_activity_mtime:
            return None
        manager.registry.activity = manager._load_activity()
        self._power_activity_mtime = current_mtime
        return list(manager.registry.activity)

    def _poll_power_settings(self):
        if self._power_manager is None:
            return None
        if self._current_settings_mtime() == self._power_settings_mtime:
            return None
        snapshot = self._power_manager.reload()
        self._power_settings_mtime = self._current_settings_mtime()
        self._power_activity_mtime = self._current_activity_mtime()
        self._power_activity_mtime = self._current_activity_mtime()
        snapshot["activity"] = list(self._power_manager.registry.activity)
        return snapshot

    def get_powers(self):
        """Return installed plugin cards and recent redacted activity."""
        snapshot = self._powers().snapshot()
        self._refresh_power_activity()
        snapshot["activity"] = list(self._power_manager.registry.activity)
        return snapshot

    def get_agents(self):
        """Return agent profiles, plugin assignments, and catalog counts."""
        return self._powers().agent_snapshot()

    def set_agent_enabled(self, agent_id, enabled):
        manager = self._powers()
        manager.set_agent_enabled(str(agent_id), bool(enabled))
        self._power_settings_mtime = self._current_settings_mtime()
        self._send_backend({
            "type": "set_agent_enabled",
            "agent_id": str(agent_id),
            "enabled": bool(enabled),
        })
        return manager.agent_snapshot()

    def set_agent_settings(self, agent_id, values):
        result = self._powers().set_agent_settings(str(agent_id), values)
        self._power_settings_mtime = self._current_settings_mtime()
        self._send_backend({"type": "agent_settings_changed"})
        return result

    def get_agent_voices(self):
        """List installed Piper models and Windows SAPI voices."""
        voices = []
        voices_dir = self._powers().config.piper_data_dir
        if voices_dir.is_dir():
            voices.extend([
                {"id": path.stem, "name": f"Piper {path.stem}", "provider": "piper"}
                for path in sorted(voices_dir.glob("*.onnx"))
            ])
        if os.name != "nt":
            return {"voices": voices, "error": None if voices else "No local Piper voices are installed."}
        try:
            import pyttsx3

            engine = pyttsx3.init(driverName="sapi5")
            voices.extend([
                {"id": voice.id, "name": voice.name, "provider": "sapi"}
                for voice in engine.getProperty("voices") or []
            ])
            engine.stop()
            return {"voices": voices, "error": None}
        except (ImportError, RuntimeError, OSError) as error:
            return {"voices": [], "error": str(error)}

    def get_agent_models(self):
        """Return configured free-fallback models that can be selected per agent."""
        from sunday.ai.providers import ProviderRouter

        config = SundayConfig.load(self.base_dir)
        router = ProviderRouter.from_env(config.environ)
        return [
            f"{provider.name}/{model}"
            for provider in router.providers.values()
            if provider.api_key
            for model in provider.models
        ]

    def preview_agent_voice(self, agent_id):
        """Ask the backend to preview one agent's configured voice."""
        if str(agent_id) not in self._powers().agents:
            raise KeyError(f"Agent is not installed: {agent_id}")
        return bool(self._send_backend({
            "type": "preview_agent_voice",
            "agent_id": str(agent_id),
        }))

    def get_catalog(self, query="", section="", status="", agent=""):
        """Return filtered capability entries and full coverage counts."""
        return self._powers().catalog(
            query=query, section=section, status=status, agent=agent
        )

    def reload_plugins(self):
        snapshot = self._powers().reload()
        self._power_settings_mtime = self._current_settings_mtime()
        self._power_activity_mtime = self._current_activity_mtime()
        snapshot["activity"] = list(self._powers().registry.activity)
        self._send_backend({"type": "reload_plugins"})
        return snapshot

    def set_plugin_enabled(self, plugin_id, enabled):
        snapshot = self._powers().set_enabled(str(plugin_id), bool(enabled))
        self._power_settings_mtime = self._current_settings_mtime()
        self._power_activity_mtime = self._current_activity_mtime()
        snapshot["activity"] = list(self._powers().registry.activity)
        self._send_backend({
            "type": "set_plugin_enabled",
            "plugin_id": str(plugin_id),
            "enabled": bool(enabled),
        })
        return snapshot

    def set_plugin_settings(self, plugin_id, values):
        settings = self._powers().set_plugin_settings(str(plugin_id), values)
        self._power_settings_mtime = self._current_settings_mtime()
        self._power_activity_mtime = self._current_activity_mtime()
        self._send_backend({"type": "reload_plugins"})
        return settings

    def test_plugin(self, plugin_id):
        result = self._powers().health_check(str(plugin_id))
        self._power_settings_mtime = self._current_settings_mtime()
        self._power_activity_mtime = self._current_activity_mtime()
        self._send_backend({"type": "reload_plugins"})
        return result

    def get_panel_data(self, plugin_id, panel_id, arguments=None):
        """Read panel data through a declared safe data tool."""
        manager = self._powers()
        entry = manager.plugins.get(str(plugin_id))
        if not entry:
            raise KeyError(f"Plugin is not installed: {plugin_id}")
        manifest = entry["manifest"]
        panel = next((item for item in manifest.panels if item["id"] == panel_id), None)
        if panel is None:
            raise KeyError(f"Panel is not declared: {panel_id}")
        tool_name = panel.get("data_tool")
        if not tool_name:
            return {"ok": True, "data": {}}
        tool = manager.registry.get(tool_name)
        if tool is None:
            raise KeyError(f"Panel data tool is not registered: {tool_name}")
        if tool.requires_confirmation:
            raise PermissionError("Panel data tools cannot require confirmation.")
        res = manager.registry.execute(
            tool_name,
            arguments if isinstance(arguments, dict) else {},
            spoken_confirmation=False,
        )
        return {
            "ok": res.ok,
            "speech": res.speech,
            "display": res.display,
            "data": res.data,
        }

    def run_panel_action(self, plugin_id, panel_id, tool_name, arguments=None):
        """Route panel actions through the core plugin registry safety gate."""
        manager = self._powers()
        entry = manager.plugins.get(str(plugin_id))
        if not entry:
            raise KeyError(f"Plugin is not installed: {plugin_id}")
        manifest = entry["manifest"]
        panel = next((item for item in manifest.panels if item["id"] == panel_id), None)
        if panel is None:
            raise KeyError(f"Panel is not declared: {panel_id}")
        action = next((item for item in panel["actions"] if item["tool"] == tool_name), None)
        if action is None:
            raise PermissionError("Panel action is not declared.")
        tool = manager.registry.get(str(tool_name))
        if tool is None:
            raise KeyError(f"Tool is not registered: {tool_name}")
        if tool.risk != action["risk"]:
            raise PermissionError("Panel action risk differs from its tool declaration.")
        merged_args = dict(action.get("arguments") or {})
        if isinstance(arguments, dict):
            merged_args.update(arguments)
        if tool.requires_confirmation:
            self._send_backend({
                "type": "panel_action",
                "tool": str(tool_name),
                "arguments": merged_args,
                "agent_id": tool.agent_id,
            })
            return {"ok": False, "speech": "Voice confirmation is required.", "data": {"confirmation_required": True}}
        res = manager.registry.execute(
            str(tool_name),
            merged_args,
            spoken_confirmation=False,
        )
        return {
            "ok": res.ok,
            "speech": res.speech,
            "display": res.display,
            "data": res.data,
        }

    def set_plugins_killed(self, disabled):
        result = self._powers().set_kill_switch(bool(disabled))
        self._power_settings_mtime = self._current_settings_mtime()
        self._power_activity_mtime = self._current_activity_mtime()
        self._send_backend({"type": "set_plugins_killed", "disabled": bool(disabled)})
        return result

    def close_powers(self):
        if self._power_manager is not None:
            self._power_manager.close()
            self._power_manager = None
            self._power_settings_mtime = None
            self._power_activity_mtime = None

    def _read_events(self):
        events = []
        try:
            size = self.events_path.stat().st_size
            if size < self.event_offset:
                self.event_offset = 0
            with self.events_path.open("rb") as stream:
                stream.seek(self.event_offset)
                while True:
                    line = stream.readline()
                    if not line or not line.endswith(b"\n"):
                        break
                    self.event_offset += len(line)
                    try:
                        event = json.loads(line.decode("utf-8"))
                    except (UnicodeDecodeError, json.JSONDecodeError) as error:
                        print(f"Skipping invalid Sunday HUD event: {error}")
                        continue
                    if isinstance(event, dict):
                        events.append(event)
        except FileNotFoundError:
            return events
        except OSError as error:
            print(f"Could not read Sunday HUD events: {error}")
        return events

    def _read_status(self):
        try:
            value = json.loads(self.status_path.read_text(encoding="utf-8"))
        except FileNotFoundError:
            return {}
        except (OSError, json.JSONDecodeError) as error:
            print(f"Could not read Sunday HUD status: {error}")
            return {}
        if not isinstance(value, dict):
            print("Ignoring non-object Sunday HUD status snapshot.")
            return {}
        return value

    def _read_settings(self):
        try:
            value = json.loads(self.settings_path.read_text(encoding="utf-8"))
        except FileNotFoundError:
            return dict(DEFAULT_SETTINGS)
        except (OSError, json.JSONDecodeError) as error:
            print(f"Could not read Sunday HUD settings: {error}")
            return dict(DEFAULT_SETTINGS)
        try:
            return SundaySettings.from_mapping(value).to_dict()
        except ValueError as error:
            print(f"Invalid Sunday settings: {error}")
            return dict(DEFAULT_SETTINGS)

    def _system_metrics(self):
        now = time.monotonic()
        if now - self._metrics_updated >= 2.0:
            try:
                import psutil
            except ImportError as error:
                print(f"System telemetry unavailable; install psutil: {error}")
            else:
                self._metrics = {
                    "cpu_percent": psutil.cpu_percent(interval=None),
                    "memory_percent": psutil.virtual_memory().percent,
                }
            self._metrics_updated = now

        uptime_seconds = None
        if self.assistant_pid is not None:
            try:
                import psutil
            except ImportError as error:
                print(f"Assistant uptime unavailable: {error}")
            else:
                try:
                    uptime_seconds = max(
                        0.0,
                        time.time() - psutil.Process(self.assistant_pid).create_time(),
                    )
                except (psutil.Error, OSError, ValueError) as error:
                    print(f"Assistant uptime unavailable: {error}")
        return {**self._metrics, "assistant_uptime_seconds": uptime_seconds}

    def poll(self):
        if self.demo:
            return self._poll_demo()
        with self._lock:
            events = self._read_events()
            status = self._read_status()
            result = {
                "events": events,
                "status": status,
                "telemetry": self._system_metrics(),
            }
            powers = self._poll_power_settings()
            if powers is not None:
                result["powers"] = powers
            activity = self._refresh_power_activity()
            if activity is not None:
                result["powers_activity"] = activity
            task = self._read_task()
            if task is not None:
                result["task"] = task
            return result

    def _read_task(self):
        """Latest task-engine snapshot written by the backend, if any."""
        path = self.base_dir / "sunday_task.json"
        try:
            value = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return None
        return value if isinstance(value, dict) else None

    def _poll_demo(self):
        states = (
            ("idle", 1.5),
            ("listening", 2.0),
            ("recognizing", 1.4),
            ("thinking", 2.0),
            ("speaking", 2.4),
            ("confirmation", 2.0),
            ("error", 2.0),
            ("offline", 1.5),
        )
        elapsed = time.monotonic() - self._demo_started
        if self.demo_state in {state for state, _duration in states}:
            action = self.demo_state
            stage_elapsed = 0.0
        else:
            cycle = sum(duration for _state, duration in states)
            stage_time = elapsed % cycle
            action = states[-1][0]
            stage_elapsed = 0.0
            for state, duration in states:
                if stage_time < duration:
                    action = state
                    stage_elapsed = stage_time
                    break
                stage_time -= duration

        status = {
            "action": action,
            "timestamp": time.time(),
            "mode": "speak",
            "mic_level": (
                max(0.0, min(1.0, 0.25 + 0.18 * math.sin(elapsed * 6)))
                if action == "listening"
                else 0.0
            ),
            "mic_muted": False,
            "provider": None,
            "model": None,
            "response_ms": None,
            "demo": True,
        }
        event = None
        if action != self._demo_stage:
            event = dict(status)
            if action == "thinking":
                event["user_command"] = "What is the current system status?"
            elif action == "speaking":
                event["ai_response"] = "All systems are responding normally."
            elif action == "confirmation":
                event["confirmation"] = {
                    "action": "restart this computer",
                    "expires_at": time.time() + 30,
                }
            elif action == "error":
                event["error"] = "Demo-only error state."
            self._demo_stage = action
        if action == "speaking":
            status["ai_response"] = "All systems are responding normally."
        elif action == "confirmation":
            status["confirmation"] = {
                "action": "restart this computer",
                "expires_at": time.time() + max(0.0, 30.0 - stage_elapsed),
            }
        elif action == "error":
            status["error"] = "Demo-only error state."
        return {
            "events": [event] if event else [],
            "status": status,
            "telemetry": {
                "cpu_percent": None,
                "memory_percent": None,
                "assistant_uptime_seconds": None,
            },
            "demo": True,
        }

    def get_history(self):
        if self.demo:
            return []
        try:
            history = json.loads(self.history_path.read_text(encoding="utf-8"))
        except FileNotFoundError:
            return []
        except (OSError, json.JSONDecodeError) as error:
            print(f"Could not read Sunday chat history: {error}")
            return []
        return history if isinstance(history, list) else []

    def get_settings(self):
        return self._read_settings()

    def _write_json(self, directory, value):
        directory.mkdir(parents=True, exist_ok=True)
        with self._lock:
            self._sequence += 1
            filename = (
                f"{time.time_ns():020d}-{self._sequence:06d}-"
                f"{uuid.uuid4().hex}.json"
            )
        target = directory / filename
        temporary = target.with_suffix(".tmp")
        temporary.write_text(json.dumps(value), encoding="utf-8")
        os.replace(temporary, target)
        return target

    def _send_backend(self, value):
        if self.demo:
            return False
        return str(self._write_json(self.commands_dir, value))

    def _send_window(self, action):
        if self.demo:
            return False
        return str(self._write_json(self.window_commands_dir, {"action": action}))

    def send_text(self, text):
        value = str(text or "").strip()
        if not value:
            return False
        return bool(self._send_backend({"type": "send", "text": value}))

    def activate_once(self):
        unmute_sent = self._send_backend({"type": "mute_mic", "muted": False})
        activation_sent = self._send_backend({"type": "activate_once"})
        return bool(unmute_sent and activation_sent)

    def set_mic_muted(self, muted):
        return bool(self._send_backend({"type": "mute_mic", "muted": bool(muted)}))

    def stop_speech(self):
        return bool(self._send_backend({"type": "stop_speech"}))

    def decide_approval(self, approval_id, decision):
        """Approve/Deny button. Sends only the exact displayed approval id;
        the backend acts only if it matches the action currently pending."""
        approval_id = str(approval_id or "").strip()
        decision = str(decision or "").strip().lower()
        if not re.fullmatch(r"[0-9a-f]{16}", approval_id) or decision not in {"approve", "deny"}:
            return False
        return bool(self._send_backend({
            "type": "approval_decision",
            "approval_id": approval_id,
            "decision": decision,
        }))

    def cancel_task(self, task_id=""):
        return bool(self._send_backend({"type": "cancel_task", "task_id": str(task_id or "")}))

    def clear_history(self):
        return bool(self._send_backend({"type": "clear_history"}))

    def restart_assistant(self):
        return bool(self._send_window("restart_assistant"))

    def set_settings(self, settings):
        if not isinstance(settings, dict):
            raise TypeError("Settings must be an object.")
        if "wake_word_threshold" in settings:
            try:
                _clamped, was_clamped, warning = clamp_wake_word_threshold(
                    settings["wake_word_threshold"]
                )
                if was_clamped and warning:
                    print(f"[settings] {warning}")
            except (TypeError, ValueError):
                pass
        values = SundaySettings.from_mapping(
            {**self._read_settings(), **settings}
        ).to_dict()
        if self.demo:
            return values
        config = SundayConfig.load(
            self.base_dir,
            environ={"SUNDAY_SETTINGS_FILE": str(self.settings_path)},
        )
        config.save_settings(values)
        self._send_backend({"type": "settings", "settings": values})
        if self.window is not None:
            self.window.on_top = values["always_on_top"]
        return values

    def show_mini(self):
        self._send_window("show_mini")
        if self.window is not None:
            self.window.hide()

    def show_hud(self):
        if not self.demo:
            self._write_json(self.hud_control_dir, {"action": "show_hud"})

    def close_app(self):
        return bool(self._send_window("close_app"))
