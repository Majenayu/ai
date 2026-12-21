"""Pure energy-based voice activity detection (no audio dependencies).

Samples may be int16-range ints or floats in [-1, 1]; energy is RMS after
normalising ints by 32768 when magnitudes exceed 1.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Sequence


@dataclass(frozen=True)
class Segment:
    start_frame: int
    end_frame: int  # exclusive
    start_sample: int
    end_sample: int


def frame_energy(samples: Sequence[float]) -> float:
    if not samples:
        return 0.0
    scale = 32768.0 if max(abs(s) for s in samples) > 1.0 else 1.0
    return math.sqrt(sum((s / scale) ** 2 for s in samples) / len(samples))


class VoiceActivityDetector:
    """Streaming VAD with hangover (bridges short pauses inside speech)."""

    def __init__(
        self,
        *,
        threshold: float = 0.02,
        hangover_frames: int = 3,
        min_speech_frames: int = 2,
    ) -> None:
        if threshold <= 0:
            raise ValueError("threshold must be positive")
        self.threshold = threshold
        self.hangover_frames = hangover_frames
        self.min_speech_frames = min_speech_frames
        self._speech_run = 0
        self._silence_run = 0
        self.active = False

    def process_frame(self, samples: Sequence[float]) -> bool:
        """Feed one frame; return True while speech is considered active."""
        loud = frame_energy(samples) >= self.threshold
        if loud:
            self._speech_run += 1
            self._silence_run = 0
            if self._speech_run >= self.min_speech_frames:
                self.active = True
        else:
            self._silence_run += 1
            if self.active and self._silence_run > self.hangover_frames:
                self.active = False
                self._speech_run = 0
            elif not self.active:
                self._speech_run = 0
        return self.active

    def reset(self) -> None:
        self._speech_run = self._silence_run = 0
        self.active = False

    def segment(self, samples: Sequence[float], *, frame_size: int = 320) -> list[Segment]:
        """Split a buffer into speech segments (frame indices + sample span)."""
        if frame_size <= 0:
            raise ValueError("frame_size must be positive")
        detector = VoiceActivityDetector(
            threshold=self.threshold, hangover_frames=self.hangover_frames,
            min_speech_frames=self.min_speech_frames)
        segments: list[Segment] = []
        start: int | None = None
        frame_count = math.ceil(len(samples) / frame_size) if samples else 0
        for index in range(frame_count):
            frame = samples[index * frame_size:(index + 1) * frame_size]
            was_active = detector.active
            now_active = detector.process_frame(frame)
            if now_active and not was_active:
                # Speech really began min_speech_frames ago.
                start = max(0, index - self.min_speech_frames + 1)
            elif was_active and not now_active and start is not None:
                end = index - self.hangover_frames
                segments.append(Segment(start, end, start * frame_size,
                                        min(len(samples), end * frame_size)))
                start = None
        if start is not None:
            segments.append(Segment(start, frame_count, start * frame_size,
                                    len(samples)))
        return segments
