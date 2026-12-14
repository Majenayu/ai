"""Typed environment and local-settings configuration for Sunday."""

from dataclasses import asdict, dataclass, field
import json
import os
from pathlib import Path
from typing import Any, Mapping

from dotenv import load_dotenv


WAKE_WORD_THRESHOLD_MIN = 0.10
WAKE_WORD_THRESHOLD_MAX = 0.80


def clamp_wake_word_threshold(value: Any) -> tuple[float, bool, str | None]:
    """Clamp wake-word threshold to a usable range and report any adjustment."""
    numeric = float(value)
    clamped = round(max(WAKE_WORD_THRESHOLD_MIN, min(WAKE_WORD_THRESHOLD_MAX, numeric)), 2)
    if numeric < WAKE_WORD_THRESHOLD_MIN:
        return (
            clamped,
            True,
            f"Wake-word threshold {numeric:.2f} is too low and would false-trigger; clamped to {clamped:.2f}.",
        )
    if numeric > WAKE_WORD_THRESHOLD_MAX:
        return (
            clamped,
            True,
            f"Wake-word threshold {numeric:.2f} is too high for reliable detection; clamped to {clamped:.2f}.",
        )
    return clamped, False, None


@dataclass(frozen=True)
class SundaySettings:
    wake_word_threshold: float = 0.5
    voice_speed: int = 160
    chime_enabled: bool = True
    always_on_top: bool = False
    start_minimized: bool = False
    reduced_motion: bool = False
    mic_device: str | None = None
    voice_id: str | None = None
    plugins_killed: bool = False
    plugins_enabled: dict[str, bool] = field(default_factory=dict)
    plugin_settings: dict[str, dict[str, Any]] = field(default_factory=dict)
    agents_enabled: dict[str, bool] = field(default_factory=dict)
    agent_settings: dict[str, dict[str, Any]] = field(default_factory=dict)
    active_agent_id: str = "sunday"
    active_profile_id: str = "default"

    @classmethod
    def from_mapping(cls, value: Mapping[str, Any] | None) -> "SundaySettings":
        source = value if isinstance(value, Mapping) else {}
        try:
            threshold, _clamped, _warning = clamp_wake_word_threshold(
                source.get("wake_word_threshold", 0.5)
            )
            speed = max(80, min(300, int(source.get("voice_speed", 160))))
        except (TypeError, ValueError) as error:
            raise ValueError(f"Invalid numeric Sunday setting: {error}") from error
        enabled = source.get("plugins_enabled", {})
        plugin_settings = source.get("plugin_settings", {})
        agents_enabled = source.get("agents_enabled", {})
        agent_settings = source.get("agent_settings", {})
        if not isinstance(enabled, dict) or not all(
            isinstance(key, str) and isinstance(flag, bool)
            for key, flag in enabled.items()
        ):
            raise ValueError("plugins_enabled must map plugin IDs to booleans.")
        if not isinstance(plugin_settings, dict) or not all(
            isinstance(key, str) and isinstance(settings, dict)
            for key, settings in plugin_settings.items()
        ):
            raise ValueError("plugin_settings must map plugin IDs to settings objects.")
        if not isinstance(agents_enabled, dict) or not all(
            isinstance(key, str) and isinstance(flag, bool)
            for key, flag in agents_enabled.items()
        ):
            raise ValueError("agents_enabled must map agent IDs to booleans.")
        if not isinstance(agent_settings, dict) or not all(
            isinstance(key, str) and isinstance(settings, dict)
            for key, settings in agent_settings.items()
        ):
            raise ValueError("agent_settings must map agent IDs to settings objects.")
        mic_device = source.get("mic_device")
        voice_id = source.get("voice_id")
        return cls(
            wake_word_threshold=threshold,
            voice_speed=speed,
            chime_enabled=bool(source.get("chime_enabled", True)),
            always_on_top=bool(source.get("always_on_top", False)),
            start_minimized=bool(source.get("start_minimized", False)),
            reduced_motion=bool(source.get("reduced_motion", False)),
            mic_device=str(mic_device).strip() if mic_device else None,
            voice_id=str(voice_id).strip() if voice_id else None,
            plugins_killed=bool(source.get("plugins_killed", False)),
            plugins_enabled=dict(enabled),
            plugin_settings={key: dict(settings) for key, settings in plugin_settings.items()},
            agents_enabled=dict(agents_enabled),
            agent_settings={key: dict(settings) for key, settings in agent_settings.items()},
            active_agent_id=str(source.get("active_agent_id", "sunday")).strip().lower() or "sunday",
            active_profile_id=str(source.get("active_profile_id", "default")).strip().lower() or "default",
        )

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class SundayConfig:
    """Resolved paths, environment values, and local UI/plugin settings."""

    base_dir: Path
    environ: Mapping[str, str]
    settings_path: Path
    settings: SundaySettings
    memory_turns: int
    turn_time_budget_seconds: float
    model_request_timeout_seconds: float
    tool_classifier_timeout_seconds: float
    use_groq_stt: bool
    groq_stt_model: str
    piper_voice: str
    piper_data_dir: Path
    commands_dir: Path
    status_file: Path
    event_file: Path
    window_commands_dir: Path
    hud_control_dir: Path
    hud_error_file: Path

    def path_from_environment(self, key: str, default: str | Path) -> Path:
        """Resolve an optional runtime path override through the config layer."""
        fallback = Path(default)
        value = Path(self.environ.get(key, str(fallback))).expanduser()
        return value if value.is_absolute() else self.base_dir / value

    @classmethod
    def load(
        cls,
        base_dir: str | Path,
        environ: Mapping[str, str] | None = None,
    ) -> "SundayConfig":
        root = Path(base_dir).resolve()
        if environ is None:
            load_dotenv(root / ".env")
            env: Mapping[str, str] = os.environ
        else:
            env = environ

        def path_value(key: str, default: str) -> Path:
            path = Path(env.get(key, default)).expanduser()
            return path if path.is_absolute() else root / path

        settings_path = path_value("SUNDAY_SETTINGS_FILE", "sunday_settings.json")
        try:
            raw_settings = json.loads(settings_path.read_text(encoding="utf-8"))
        except FileNotFoundError:
            raw_settings = {}
        except (OSError, json.JSONDecodeError) as error:
            raise ValueError(f"Could not load Sunday settings at {settings_path}: {error}") from error
        if not isinstance(raw_settings, dict):
            raise ValueError("Sunday settings JSON must contain an object.")
        raw_settings = {
            "wake_word_threshold": env.get("SUNDAY_WAKE_WORD_THRESHOLD", "0.5"),
            "voice_speed": env.get("SUNDAY_VOICE_SPEED", "160"),
            "chime_enabled": env.get("SUNDAY_CHIME_ENABLED", "true").strip().lower()
            in {"1", "true", "yes", "on"},
            "mic_device": env.get("SUNDAY_MIC_DEVICE") or None,
            **raw_settings,
        }
        settings = SundaySettings.from_mapping(raw_settings)
        try:
            memory_turns = max(1, int(env.get("SUNDAY_MEMORY_TURNS", "6")))
            turn_budget = max(0.1, float(env.get("SUNDAY_TURN_TIME_BUDGET_SECONDS", "12")))
            model_timeout = max(
                0.1, float(env.get("SUNDAY_MODEL_REQUEST_TIMEOUT_SECONDS", "5"))
            )
            classifier_timeout = max(
                0.1, float(env.get("SUNDAY_TOOL_CLASSIFIER_TIMEOUT_SECONDS", "2.5"))
            )
        except (TypeError, ValueError) as error:
            raise ValueError(f"Invalid Sunday timing configuration: {error}") from error
        return cls(
            base_dir=root,
            environ=env,
            settings_path=settings_path,
            settings=settings,
            memory_turns=memory_turns,
            turn_time_budget_seconds=turn_budget,
            model_request_timeout_seconds=model_timeout,
            tool_classifier_timeout_seconds=classifier_timeout,
            use_groq_stt=env.get("SUNDAY_USE_GROQ_STT", "false").strip().lower()
            in {"1", "true", "yes", "on"},
            groq_stt_model=env.get("GROQ_STT_MODEL", "whisper-large-v3-turbo").strip(),
            piper_voice=env.get("SUNDAY_PIPER_VOICE", "en_US-lessac-medium"),
            piper_data_dir=path_value("SUNDAY_PIPER_DATA_DIR", "voices"),
            commands_dir=path_value("SUNDAY_COMMANDS_DIR", "sunday_commands"),
            status_file=path_value("SUNDAY_STATUS_FILE", "sunday_status.json"),
            event_file=path_value("SUNDAY_EVENT_FILE", "sunday_events.jsonl"),
            window_commands_dir=path_value(
                "SUNDAY_WINDOW_COMMANDS_DIR", "sunday_window_commands"
            ),
            hud_control_dir=path_value("SUNDAY_HUD_CONTROL_DIR", "sunday_hud_control"),
            hud_error_file=path_value("SUNDAY_HUD_ERROR_FILE", "sunday_hud_error.json"),
        )

    def save_settings(self, settings: SundaySettings | Mapping[str, Any]) -> SundaySettings:
        resolved = (
            settings
            if isinstance(settings, SundaySettings)
            else SundaySettings.from_mapping(settings)
        )
        self.settings_path.parent.mkdir(parents=True, exist_ok=True)
        temporary = self.settings_path.with_suffix(self.settings_path.suffix + ".tmp")
        temporary.write_text(
            json.dumps(resolved.to_dict(), indent=2),
            encoding="utf-8",
        )
        os.replace(temporary, self.settings_path)
        return resolved
