# PHASE 4 — BETTER VOICE AND LOCAL INTELLIGENCE

**Goal:** lower latency, more natural conversation, offline capability, clear privacy controls — improving the existing voice stack, not replacing it blindly.
**Prerequisites:** Phase 0 (environment facts recorded). Phase 0.5 (state extraction) makes this far easier.
**Branch:** `phase-4-voice`.
**Note:** you can do this phase before Phase 5 if voice matters more to you than computer control.

## Files to give the AI
`09_VOICE_AND_LOCAL_AI_PLAN.md`, `10_DEPENDENCIES_COSTS_AND_PRIVACY.md`, `docs/ENVIRONMENT.md` (your hardware), `sunday/core/runtime.py` lines 525–1194 (TTS, STT, wake word, listening) in two slices, `sunday/voice/audio_devices.py`, `sunday/voice/manager.py`, `sunday/ai/providers.py`, `tests/test_audio_devices.py`, `tests/test_gui_state.py`.

## Milestones

### M1 — Measure first
Record a baseline with the existing `timing_log` events: wake-to-text, text-to-reply, reply-to-first-audio, for 20 typical commands. Record false wake-ups per hour of idle time and misses per 20 attempts at normal volume. Save to `docs/PERFORMANCE_BASELINE.md`. Without this you cannot know whether anything improved.

### M2 — Extract voice into modules with interfaces
Create `sunday/voice/` modules for wake detection, VAD, STT, TTS and a **session state machine** (idle → listening → recognizing → thinking → speaking, plus muted/offline/follow-up). Each engine implements a small interface so fakes can replace it in tests. `runtime.py` calls the session object; behaviour stays the same. Tests use fake audio files and fake engines.

### M3 — VAD and endpointing
Add Silero VAD (or WebRTC VAD as a lighter alternative) to decide when you stop speaking; keep the current energy threshold as a fallback. Tune start/stop silence durations; make them settings. Measure improvement in "time from last word to transcript".

### M4 — Local STT
Implement a **faster-whisper** engine (model size chosen from your hardware notes; start with `base.en` or `small.en`), a **Vosk** light engine, and keep Google and Groq as optional. Provide a settings choice and an automatic fallback chain with clear HUD indication of which engine is active. Build a small **private evaluation set**: record ~30 of your own typical commands (WAV files stay local, never committed) and compute word-error rate per engine; choose based on data. Report CPU/RAM use while idle and while transcribing.
Tests: engine-selection and fallback logic with fakes; WER script on local data (manual).

### M5 — Conversation without repeated wake words
Implement the follow-up window (doc 09 §2): after Sunday speaks, keep listening for a short period; extend while the conversation continues; end on silence, "thanks", "that's all" or "go to sleep". Show a distinct HUD state and a countdown/indicator so you always know when the mic is open. Setting to disable. State-machine tests for every transition.

### M6 — Interruptible speech
Make "stop" and the wake word interrupt speech promptly. Decide echo handling per doc 09 §2 (pause wake detection except a stop keyword while speaking, or recommend headphones). Measure interrupt latency; target under about a second.

### M7 — TTS improvements
Sentence-by-sentence synthesis and immediate playback of the first sentence; keep Piper and SAPI fallback; short acknowledgement before long tasks; optional evaluation of another local TTS. Verify voices' licences before adopting.

### M8 — Local LLM through Ollama (optional but valuable)
1. Install Ollama; pull one small and one medium instruct model that fit your RAM (doc 09 §3.5; verify availability).
2. Document the Ollama settings in the README (they exist in code already).
3. Add provider roles: classifier → small local model; chat → cloud or local by setting; planner → best available.
4. Run the Phase 2 planner evaluation set against each local model; record results in `docs/MODEL_EVALUATION.md`.
5. Implement **local-only mode**: a single setting that blocks every cloud provider and every network tool except an allowlist. Prove it with a test that fails on any outbound socket and a manual firewall check.
6. Health check at start-up: list available models, warn when a configured ID is missing.

### M9 — Privacy controls
Visible mic state; mute hotkey option; "stop listening" voice command; no audio persistence by default; optional debugging capture that auto-deletes; HUD shows cloud/local for STT and LLM.

## Acceptance criteria
- Baseline vs new measurements recorded; at least the end-of-speech→transcript time and offline behaviour improved, or the reasons documented.
- With internet disabled and local STT + local model installed, a spoken conversation and a local tool command work.
- State machine tests pass; manual checklist items ticked.
- Local-only mode proven.
- No new mandatory paid/cloud dependency.

## Pitfalls
- Large models make the PC sluggish; test with your normal apps open.
- Don't commit recorded audio or models.
- Don't claim "fully local" until the local-only test passes.
- PyTorch-based packages can add gigabytes; prefer ONNX/CTranslate2 routes and check install size first.
