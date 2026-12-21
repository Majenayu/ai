"""Conversation state machine: wake -> listen -> speak -> follow-up window.

All methods take an explicit ``now`` (monotonic seconds) so behaviour is
deterministic in tests; the live loop passes ``time.monotonic()``.
"""

from __future__ import annotations

from enum import Enum


class ConversationState(Enum):
    IDLE = "idle"
    LISTENING = "listening"
    SPEAKING = "speaking"
    FOLLOW_UP = "follow_up"  # listening without a wake word, briefly
    STOPPED = "stopped"


class FollowUpWindow:
    def __init__(self, *, follow_up_seconds: float = 8.0) -> None:
        if follow_up_seconds <= 0:
            raise ValueError("follow_up_seconds must be positive")
        self.follow_up_seconds = follow_up_seconds
        self.state = ConversationState.IDLE
        self._deadline: float | None = None

    @property
    def accepts_speech(self) -> bool:
        return self.state in (ConversationState.LISTENING, ConversationState.FOLLOW_UP)

    def wake(self, now: float) -> ConversationState:
        if self.state is not ConversationState.STOPPED:
            self.state = ConversationState.LISTENING
            self._deadline = None
        return self.state

    def speech_started(self, now: float) -> ConversationState:
        """User started speaking: cancels playback/follow-up expiry."""
        if self.state in (ConversationState.FOLLOW_UP, ConversationState.SPEAKING):
            self.state = ConversationState.LISTENING
            self._deadline = None
        return self.state

    def response_started(self, now: float) -> ConversationState:
        if self.state is ConversationState.LISTENING:
            self.state = ConversationState.SPEAKING
        return self.state

    def response_finished(self, now: float) -> ConversationState:
        """Open the follow-up window so the user need not repeat the wake word."""
        if self.state is ConversationState.SPEAKING:
            self.state = ConversationState.FOLLOW_UP
            self._deadline = now + self.follow_up_seconds
        return self.state

    def interrupt(self, now: float) -> ConversationState:
        """Barge-in / 'stop talking': stop speaking, keep listening briefly."""
        if self.state is ConversationState.SPEAKING:
            self.state = ConversationState.FOLLOW_UP
            self._deadline = now + self.follow_up_seconds
        return self.state

    def stop(self, now: float) -> ConversationState:
        """Hard stop ('stop', shutdown): only an explicit wake restarts."""
        self.state = ConversationState.STOPPED
        self._deadline = None
        return self.state

    def reset(self) -> ConversationState:
        self.state = ConversationState.IDLE
        self._deadline = None
        return self.state

    def tick(self, now: float) -> ConversationState:
        if (self.state is ConversationState.FOLLOW_UP
                and self._deadline is not None and now >= self._deadline):
            self.state = ConversationState.IDLE
            self._deadline = None
        return self.state

    def remaining(self, now: float) -> float:
        if self.state is ConversationState.FOLLOW_UP and self._deadline is not None:
            return max(0.0, self._deadline - now)
        return 0.0
