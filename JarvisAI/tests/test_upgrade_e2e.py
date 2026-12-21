import sys
from pathlib import Path as _P
sys.path.insert(0, str(_P(__file__).resolve().parents[1]))
"""End-to-end workflows crossing package boundaries."""

import tempfile
import unittest
from pathlib import Path

from sunday.agents_ext import AgentSpec, DelegateRequest, run_delegation
from sunday.computer_use import ApprovalDenied, FileService, ScopeConfig
from sunday.memory_service import MemoryService
from sunday.voice_pipeline import (
    ConversationState,
    FakeAudioSink,
    FakeAudioSource,
    FollowUpWindow,
    VoiceActivityDetector,
)


class TestMemoryToAgentWorkflow(unittest.TestCase):
    def test_extract_confirm_retrieve_delegate(self):
        with tempfile.TemporaryDirectory() as tmp:
            memory = MemoryService(Path(tmp) / "memory.db")
            # 1. User says something; it becomes a proposal, not a memory.
            proposals = memory.propose_from_text(
                "majen", "I prefer concise answers")
            self.assertEqual(memory.list_recent("majen"), [])
            # 2. User confirms; now it is retrievable context.
            for proposal in proposals:
                if proposal.status == "pending":
                    memory.confirm_proposal("majen", proposal.id)
            context = memory.build_context("majen", "concise answers",
                                           max_chars=500)
            self.assertIn("concise", context.lower())
            # 3. An agent receives that context through delegation.
            spec = AgentSpec(name="assistant", description="Answers",
                             tools=("memory_search",), max_steps=3)
            result = run_delegation(
                spec,
                DelegateRequest(task="How should I answer?",
                                context={"memory": context}),
                lambda s, r: {
                    "output": f"Answer style: {r.context['memory']}",
                    "steps": 1, "tool_calls": ["memory_search"]})
            self.assertEqual(result.status, "ok")
            self.assertIn("concise", result.output.lower())
            # 4. Another profile sees none of it.
            self.assertEqual(memory.build_context("guest", "concise"), "")
            memory.close()


class TestComputerFileWorkflow(unittest.TestCase):
    def test_approval_deny_then_allow(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            scope = ScopeConfig([root])
            decisions = iter([False, True])
            files = FileService(scope,
                                approval=lambda a, d: next(decisions))
            with self.assertRaises(ApprovalDenied):
                files.create_file("summary.txt", "draft")
            self.assertFalse((root / "summary.txt").exists())
            files.create_file("summary.txt", "final summary")
            self.assertEqual(files.read_text("summary.txt"), "final summary")
            self.assertEqual(
                [e.name for e in files.search_files("summary")],
                ["summary.txt"])


class TestVoiceWorkflow(unittest.TestCase):
    def test_wake_speak_follow_up_interrupt(self):
        window = FollowUpWindow(follow_up_seconds=5)
        sink = FakeAudioSink()
        vad = VoiceActivityDetector(threshold=0.1, min_speech_frames=1,
                                    hangover_frames=1)
        source = FakeAudioSource.from_samples(
            [0.0] * 20 + [0.6] * 30 + [0.0] * 20, frame_size=10)
        heard_speech = False
        while (frame := source.read_frame()) is not None:
            heard_speech = vad.process_frame(frame) or heard_speech
        self.assertTrue(heard_speech)

        window.wake(0)
        window.response_started(1)
        sink.enqueue(b"long answer part 1")
        sink.enqueue(b"long answer part 2")
        sink.play_next()
        # Barge-in: user interrupts playback.
        dropped = sink.interrupt()
        window.interrupt(2)
        self.assertEqual(dropped, 1)
        self.assertEqual(window.state, ConversationState.FOLLOW_UP)
        self.assertTrue(window.accepts_speech)
        window.tick(100)
        self.assertEqual(window.state, ConversationState.IDLE)


if __name__ == "__main__":
    unittest.main()
