# 09 — VOICE AND LOCAL INTELLIGENCE PLAN

All resource figures below are **approximate planning numbers**, not measurements. Measure on your PC in Phase 0 and Phase 4 and record the results in `docs/PERFORMANCE_BASELINE.md`. Model names and availability change — check each project's page before installing.

## 1. First, measure your hardware (Phase 0 task)

Record: CPU model and core count, RAM, free disk, GPU (model and VRAM, if any), Windows version, Python version, microphone model. These decide which local models are realistic. A typical rule: 8 GB RAM = small models only; 16 GB = comfortable for a 7–8B chat model quantised plus STT; a GPU with 6+ GB VRAM greatly speeds both.

## 2. Voice pipeline target

States (exactly as the HUD already names them): *idle → listening → recognizing → thinking → speaking*, plus *muted* and *offline*.
Flow: wake word → capture with VAD → STT → turn pipeline → TTS (streaming sentence by sentence) → **follow-up window** (keep listening for ~6–8 s without a new wake word; extend while the conversation continues; end on silence or "thanks/that's all/go to sleep") → idle.
Interrupts: wake word or "stop" during speech stops TTS immediately; the new utterance is processed. Echo cancellation is hard on a PC; the simplest reliable approach is to **pause the wake detector's trigger while TTS plays except for a "stop" keyword**, or use headphones. Document this limitation honestly.

## 3. Components and options

### 3.1 Wake word
| Option | Local | Free | Notes |
|---|---|---|---|
| openWakeWord (current) | Yes | Yes (open source; verify licence on the model you use) | Pretrained "hey jarvis" works. A custom "Sunday" word is possible by training a model with the project's tooling (needs effort and sample generation); not required. |
| Tune what you have | — | — | Adjust threshold, add a short debounce, show confidence in the HUD for tuning. |

### 3.2 Voice activity detection (VAD)
| Option | Local | Free | Resource | Notes |
|---|---|---|---|---|
| Silero VAD | Yes | Yes (MIT) | Very light, ONNX or PyTorch | Good accuracy; recommended |
| WebRTC VAD (`webrtcvad`) | Yes | Yes | Tiny | Less accurate; very low CPU |
| Current energy threshold | Yes | — | None | Crude; keep as fallback |

### 3.3 Speech-to-text (STT)
| Option | Local? | Free? | Account? | Rough resources | Quality / latency trade-off |
|---|---|---|---|---|---|
| Google web recognizer (current via SpeechRecognition) | No (online) | Free-ish; unofficial endpoint, no guarantee | No | None | Good accuracy, needs internet, can be rate-limited or change without notice |
| **faster-whisper** `base` / `small` (CTranslate2) | **Yes** | **Yes (MIT)** | No | `base` roughly 150 MB model, ~0.5–1 GB RAM; `small` roughly 500 MB, ~1–2 GB RAM; CPU int8 works | `base.en` fast but errors on names; `small.en` noticeably better, roughly 1–3 s per short command on a modern laptop CPU (measure); GPU makes it much faster |
| faster-whisper `medium`+ | Yes | Yes | No | Several GB RAM; best on GPU | Excellent accuracy; slow on CPU — only if you have a GPU |
| Vosk (Kaldi) small English model | Yes | Yes (Apache 2.0) | No | ~50 MB model, very light; streaming | Lower accuracy than Whisper, but real-time partial results and tiny footprint; good as offline fallback |
| whisper.cpp | Yes | Yes (MIT) | No | Similar to faster-whisper; separate binary | Alternative if Python packaging gives trouble |
| Groq Whisper (optional) | No | Free tier has limits and the README notes pricing exists — verify | API key | None | Fast; cloud; keep optional and off by default |

**Recommendation:** make STT a pluggable interface with three engines in this order: `faster-whisper small.en` (local default if hardware allows, else `base.en`), Vosk as light offline fallback, Google as online fallback. Choose by setting; test with a small recorded set of your own commands (Phase 4) to compare word-error rate on **your voice and mic**.

### 3.4 Text-to-speech (TTS)
| Option | Local | Free | Notes |
|---|---|---|---|
| Piper (current) | Yes | Yes — check the licence of the current maintained project and of each voice model (some are non-commercial or have their own terms) | Fast, natural enough; keep it |
| Windows SAPI (fallback) | Yes | Yes | Keep as fallback |
| Kokoro-82M | Yes | Open weights (Apache-2.0 at time of writing — verify) | More natural; heavier; evaluate optionally |
Improvements: synthesise per sentence and start playing the first sentence immediately; a short pre-recorded-style acknowledgement ("On it") before long tasks; speak the **verified** report at the end of tasks.

### 3.5 Local LLM (via Ollama, which is already supported in `providers.py`)
| Role | Model size | Rough RAM (4-bit) | Notes |
|---|---|---|---|
| Router / classifier / short answers | 1–3B class | ~2–4 GB | Fast on CPU; weak at planning |
| General assistant / planner | 7–9B class | ~5–8 GB | Practical minimum for decent JSON planning; slow on CPU alone (a few tokens/s) — a GPU helps a lot |
| Code help | 7B coder class | ~5–8 GB | Use for Forge only if you have the headroom |
Candidates to evaluate (check availability and licences at ollama.com/library): Qwen-, Llama-, Gemma- and Phi-family instruct models in small sizes. **Do not assume a model's tool-calling is reliable; test it with the Phase 2 planning test set** and record pass rates per model in `docs/MODEL_EVALUATION.md`.
Ollama itself is free, local, no account. Resource and licence terms are per model.

### 3.6 Embeddings (for memory search, optional)
A MiniLM-class sentence-embedding model (local, free, small) or an Ollama embedding model. Keep optional; SQLite full-text search is the default.

## 4. Offline behaviour matrix

| Situation | Behaviour |
|---|---|
| No internet, local STT + local LLM installed | Full voice conversation and local tools work; web/mail/calendar-sync tools say they are offline |
| No internet, no local LLM | Fast-path commands and local tools still work (parser); chat says plainly it cannot answer without a model |
| Internet but cloud keys missing/rate-limited | Falls to local LLM if present; otherwise clear message and which provider is cooling down |
| Mic unavailable | HUD shows muted/unavailable; typed input still works |

The HUD must show **online/offline** and **cloud/local** for STT and LLM separately.

## 5. Latency budget to aim for (targets, not facts)

Wake → listening cue: < 0.5 s. End of speech → transcript: < 1.5 s (local small model, depends on hardware). Transcript → first spoken words for a fast-path command: < 1.5 s. For chat: first sentence spoken as soon as it is available. Planned tasks: immediate acknowledgement, then progress messages. Record real timings per stage with the existing `timing_log` and compare before and after each change.

## 6. Privacy controls

Visible mic indicator; hardware/keyboard mute; "stop listening" voice command; no audio saved by default; optional "save last utterance for debugging" off by default and auto-deleted; clear display when any cloud STT/LLM is used.

## 7. Testing without a microphone

Provide a fake audio source that plays recorded WAV files into the pipeline; a fake wake detector; fake TTS recording the text it was asked to say. Voice **state machine** tests run on the build machine; real-microphone tests are a manual checklist (doc 13) that you tick on Windows.
