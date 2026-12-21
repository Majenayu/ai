import sys
from pathlib import Path as _P
sys.path.insert(0, str(_P(__file__).resolve().parents[1]))
import io
import json
import tempfile
import unittest
from pathlib import Path

from sunday.voice_pipeline import (
    ConversationState,
    EngineRecord,
    FakeAudioSink,
    FakeAudioSource,
    FollowUpWindow,
    LocalOnlyError,
    OllamaConfig,
    PerformanceRecorder,
    VoiceActivityDetector,
    frame_energy,
    select_stt_engine,
)


class TestVad(unittest.TestCase):
    def test_frame_energy_float_and_int16(self):
        self.assertEqual(frame_energy([]), 0.0)
        self.assertAlmostEqual(frame_energy([0.5, -0.5]), 0.5)
        self.assertAlmostEqual(frame_energy([16384, -16384]), 0.5)

    def test_streaming_with_hangover(self):
        vad = VoiceActivityDetector(threshold=0.1, hangover_frames=2,
                                    min_speech_frames=2)
        loud, quiet = [0.5] * 10, [0.0] * 10
        self.assertFalse(vad.process_frame(loud))   # needs 2 speech frames
        self.assertTrue(vad.process_frame(loud))
        self.assertTrue(vad.process_frame(quiet))   # hangover
        self.assertTrue(vad.process_frame(quiet))
        self.assertFalse(vad.process_frame(quiet))  # hangover expired

    def test_segmentation(self):
        vad = VoiceActivityDetector(threshold=0.1, hangover_frames=1,
                                    min_speech_frames=2)
        samples = [0.0] * 30 + [0.5] * 40 + [0.0] * 30
        segments = vad.segment(samples, frame_size=10)
        self.assertEqual(len(segments), 1)
        self.assertEqual(segments[0].start_sample, 30)
        self.assertEqual(segments[0].end_sample, 70)
        self.assertEqual(vad.segment([0.0] * 50, frame_size=10), [])


class TestFollowUpWindow(unittest.TestCase):
    def test_full_conversation_cycle(self):
        window = FollowUpWindow(follow_up_seconds=8)
        self.assertEqual(window.state, ConversationState.IDLE)
        self.assertFalse(window.accepts_speech)
        window.wake(0)
        self.assertTrue(window.accepts_speech)
        window.response_started(2)
        self.assertEqual(window.state, ConversationState.SPEAKING)
        window.response_finished(5)
        self.assertEqual(window.state, ConversationState.FOLLOW_UP)
        self.assertAlmostEqual(window.remaining(9), 4.0)
        window.tick(12)
        self.assertEqual(window.state, ConversationState.FOLLOW_UP)
        window.tick(13)
        self.assertEqual(window.state, ConversationState.IDLE)

    def test_interrupt_and_stop(self):
        window = FollowUpWindow(follow_up_seconds=5)
        window.wake(0)
        window.response_started(1)
        window.interrupt(2)  # barge-in: stop speaking, keep listening
        self.assertEqual(window.state, ConversationState.FOLLOW_UP)
        window.speech_started(3)
        self.assertEqual(window.state, ConversationState.LISTENING)
        window.stop(4)
        self.assertEqual(window.state, ConversationState.STOPPED)
        window.wake(5)  # wake does not revive a hard stop
        self.assertEqual(window.state, ConversationState.STOPPED)
        window.reset()
        window.wake(6)
        self.assertEqual(window.state, ConversationState.LISTENING)


class TestFakeAudio(unittest.TestCase):
    def test_source_and_sink_interrupt(self):
        source = FakeAudioSource.from_samples([0.1] * 25, frame_size=10)
        frames = []
        while (frame := source.read_frame()) is not None:
            frames.append(frame)
        self.assertEqual([len(f) for f in frames], [10, 10, 5])
        self.assertTrue(source.exhausted)

        sink = FakeAudioSink()
        sink.enqueue(b"one")
        sink.enqueue(b"two")
        self.assertTrue(sink.is_speaking)
        self.assertEqual(sink.play_next(), b"one")
        self.assertEqual(sink.interrupt(), 1)
        self.assertFalse(sink.is_speaking)
        self.assertEqual(sink.played, [b"one"])


class TestSttSelection(unittest.TestCase):
    def _record(self, name, latencies, accuracies):
        record = EngineRecord(name)
        for latency, accuracy in zip(latencies, accuracies):
            record.record(latency, accuracy)
        return record

    def test_measured_selection_with_constraints(self):
        fast = self._record("fast", [200, 220, 210], [0.90, 0.91, 0.89])
        accurate_slow = self._record("slow", [3000, 3200], [0.99, 0.99])
        unmeasured = EngineRecord("mystery")
        # Unconstrained: accuracy wins despite latency penalty maths here.
        chosen = select_stt_engine([fast, accurate_slow, unmeasured])
        self.assertIn(chosen.name, ("fast", "slow"))
        # Live constraint: slow engine is excluded, unmeasured never wins.
        chosen = select_stt_engine(
            [fast, accurate_slow, unmeasured], max_p95_latency_ms=1000)
        self.assertEqual(chosen.name, "fast")
        self.assertIsNone(select_stt_engine(
            [fast], min_accuracy=0.99))
        self.assertIsNone(select_stt_engine([unmeasured]))

    def test_record_validation(self):
        record = EngineRecord("x")
        with self.assertRaises(ValueError):
            record.record(-1, 0.5)
        with self.assertRaises(ValueError):
            record.record(10, 1.5)


class FakeOllamaResponse:
    status = 200

    def __init__(self, payload):
        self._body = io.BytesIO(json.dumps(payload).encode())

    def read(self):
        return self._body.read()

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


class TestOllama(unittest.TestCase):
    def test_local_only_guard(self):
        OllamaConfig(model="llama3", base_url="http://localhost:11434")
        OllamaConfig(model="llama3", base_url="http://127.0.0.1:11434")
        with self.assertRaises(LocalOnlyError):
            OllamaConfig(model="llama3", base_url="http://192.168.1.10:11434")
        with self.assertRaises(LocalOnlyError):
            OllamaConfig(model="llama3", base_url="https://api.example.com")
        # Explicit opt-out is allowed.
        OllamaConfig(model="llama3", base_url="http://192.168.1.10:11434",
                     local_only=False)

    def test_chat_payload_and_reply(self):
        config = OllamaConfig(model="llama3")
        seen = {}

        def opener(request, timeout):
            seen["url"] = request.full_url
            seen["body"] = json.loads(request.data.decode())
            return FakeOllamaResponse({"message": {"content": "hello"}})

        reply = config.chat([{"role": "user", "content": "hi"}], opener=opener)
        self.assertEqual(reply, "hello")
        self.assertTrue(seen["url"].endswith("/api/chat"))
        self.assertEqual(seen["body"]["model"], "llama3")
        self.assertTrue(config.health_check(
            opener=lambda req, timeout: FakeOllamaResponse({})))


class TestPerformance(unittest.TestCase):
    def test_baseline_regression_and_persistence(self):
        recorder = PerformanceRecorder()
        for sample in (100, 110, 90, 105):
            recorder.record("stt", sample)
        baseline = recorder.baseline("stt")
        self.assertEqual(baseline["count"], 4)
        self.assertAlmostEqual(baseline["mean_ms"], 101.25)
        self.assertEqual(recorder.compare("stt", 110)["status"], "ok")
        self.assertEqual(recorder.compare("stt", 500)["status"], "regression")
        self.assertEqual(recorder.compare("unknown", 1)["status"], "no_baseline")
        with recorder.measure("tts"):
            pass
        self.assertIsNotNone(recorder.baseline("tts"))

        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "perf.json"
            recorder.save(path)
            loaded = PerformanceRecorder.load(path)
            self.assertAlmostEqual(loaded.baseline("stt")["mean_ms"], 101.25)


if __name__ == "__main__":
    unittest.main()
