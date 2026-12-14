"""Per-agent Piper voice resolution with lazy loading and SAPI fallback."""

from pathlib import Path
import threading
from typing import Any


class AgentVoiceManager:
    """Resolve and cache one Piper voice per agent."""

    def __init__(self, voices_dir: str | Path):
        self.voices_dir = Path(voices_dir)
        self._cache: dict[str, Any] = {}
        self._failed: set[str] = set()
        self._lock = threading.Lock()

    def model_path(self, voice_id: str) -> Path:
        return self.voices_dir / f"{voice_id}.onnx"

    def resolve(self, agent_id: str, profile: dict, override: dict | None = None) -> dict:
        voice = dict(profile.get("voice", {}))
        if override:
            voice.update(override)
        provider = voice.get("voice_provider", voice.get("provider", "piper"))
        voice_id = str(voice.get("voice_id") or voice.get("id") or "")
        speed = int(voice.get("voice_speed", voice.get("speed", 160)))
        length_scale = float(voice.get("length_scale", 160 / max(80, speed)))
        return {
            "provider": provider,
            "id": voice_id,
            "speed": speed,
            "length_scale": max(0.5, min(2.0, length_scale)),
            "pitch": float(voice.get("pitch", 0.0)),
            "noise_scale": float(voice.get("noise_scale", 0.667)),
        }

    def load_piper(self, voice_id: str) -> Any | None:
        if voice_id in self._cache:
            return self._cache[voice_id]
        if voice_id in self._failed:
            return None
        path = self.model_path(voice_id)
        if not path.is_file():
            self._failed.add(voice_id)
            return None
        with self._lock:
            try:
                try:
                    from piper_tts.voice import PiperVoice
                except ImportError:
                    from piper.voice import PiperVoice

                voice = PiperVoice.load(str(path))
            except (ImportError, OSError, RuntimeError, ValueError) as error:
                self._failed.add(voice_id)
                print(f"[voice] Piper voice {voice_id} failed: {error}")
                return None
            self._cache[voice_id] = voice
        return voice
