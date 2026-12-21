"""Phase 4: voice pipeline primitives (pure, headless-testable)."""

from .audio import FakeAudioSink, FakeAudioSource
from .ollama import LocalOnlyError, OllamaConfig
from .perf import PerformanceRecorder
from .state import ConversationState, FollowUpWindow
from .stt import EngineRecord, select_stt_engine
from .vad import Segment, VoiceActivityDetector, frame_energy

__all__ = [
    "ConversationState", "EngineRecord", "FakeAudioSink", "FakeAudioSource",
    "FollowUpWindow", "LocalOnlyError", "OllamaConfig", "PerformanceRecorder",
    "Segment", "VoiceActivityDetector", "frame_energy", "select_stt_engine",
]
