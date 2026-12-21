"""Fake audio source/sink so the voice loop is testable without a mic."""

from __future__ import annotations

from collections import deque
from typing import Iterable, Optional, Sequence


class FakeAudioSource:
    """Yields pre-recorded frames; ``read_frame`` returns None at the end."""

    def __init__(self, frames: Iterable[Sequence[float]]) -> None:
        self._frames = deque(tuple(f) for f in frames)
        self.frames_read = 0

    @classmethod
    def from_samples(
        cls, samples: Sequence[float], frame_size: int = 320
    ) -> "FakeAudioSource":
        return cls(samples[i:i + frame_size]
                   for i in range(0, len(samples), frame_size))

    def read_frame(self) -> Optional[tuple[float, ...]]:
        if not self._frames:
            return None
        self.frames_read += 1
        return self._frames.popleft()

    @property
    def exhausted(self) -> bool:
        return not self._frames


class FakeAudioSink:
    """Records utterances queued for playback; supports interrupt."""

    def __init__(self) -> None:
        self.queued: deque[bytes] = deque()
        self.played: list[bytes] = []
        self.interrupt_count = 0

    def enqueue(self, audio: bytes) -> None:
        self.queued.append(audio)

    def play_next(self) -> Optional[bytes]:
        if not self.queued:
            return None
        chunk = self.queued.popleft()
        self.played.append(chunk)
        return chunk

    def play_all(self) -> list[bytes]:
        while self.queued:
            self.play_next()
        return list(self.played)

    def interrupt(self) -> int:
        """Drop everything queued (barge-in).  Returns chunks dropped."""
        dropped = len(self.queued)
        self.queued.clear()
        self.interrupt_count += 1
        return dropped

    @property
    def is_speaking(self) -> bool:
        return bool(self.queued)
