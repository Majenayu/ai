# 02 — CAPABILITY MATRIX

Status labels (as you required):
- **VERIFIED** = fully implemented and verified (I saw code **and** a passing test, or reproduced behaviour)
- **UNTESTED** = implemented but not sufficiently tested
- **PARTIAL** = partially implemented
- **SETUP** = requires external setup
- **HARDWARE** = requires hardware
- **BROKEN** = a verified defect
- **PLANNED** = only planned or documented

"Verified" below means verified in a Linux sandbox for pure-Python logic only. Anything that touches Windows, audio or live APIs is at best UNTESTED here — confirm on your PC with the Phase 0 checks.

## A. Core platform

| Capability | Existing implementation | Actual status | Limitations | Upgrade |
|---|---|---|---|---|
| Plugin registry (schemas, enable, kill switch) | `sunday/plugins/registry.py`, `loader.py`, `manifest.py` | VERIFIED (tests pass) | Returns only speech via `run()`; `spoken_confirmation` is a bare boolean | Return structured results; replace boolean with approval token (Phase 2) |
| Argument validation | `validate_arguments` / `_validate_value` | VERIFIED | Covers JSON-schema subset only | Add tests for edge types; keep |
| Plugin permissions | Manifest `permissions`, `PluginContext.require_permission` | PARTIAL | Declared and checked only if plugin code calls `require_permission`; not enforced centrally per tool call | Central enforcement and path scopes (Phase 5) |
| Global kill switch | Registry + settings | VERIFIED | — | Also stop the future planner (Phase 2) |
| Scheduler | `sunday/plugins/scheduler.py` | PARTIAL | Job deleted before it runs; no retry or missed-job policy | Run-then-remove with retry (Phase 1) |
| Config and settings | `sunday/config.py`, `sunday_settings.json` | UNTESTED for edge cases | JSON settings written non-atomically? (verify) | Atomic writes, schema version |
| Logging | `sunday/logging_setup.py`, many `print` calls | PARTIAL | Mixed print and logging; no audit log | Structured audit log (Phase 5) |

## B. Language and intelligence

| Capability | Existing implementation | Actual status | Limitations | Upgrade |
|---|---|---|---|---|
| Local command parsing | `local_parser.py`, `local_tool_intent` | PARTIAL | Rule order bug (0022); brittle phrasing; title→ID gaps (0003) | Fix order; entity resolution; keep as fast path |
| Model tool classification | `classify_tool_intent` | PARTIAL | One tool max, all ~122 tool schemas every call, 2.5 s timeout, no agent scoping | Per-agent tool shortlist; planner (Phase 2) |
| Chat | `chat_with_ai` | UNTESTED live | 6-turn memory; 4 hard-coded canned answers | Remove canned answers; memory retrieval (Phase 3) |
| "No fake action" guard | `_enforce_no_fake_action_reply` | VERIFIED by tests (regex) | Regex heuristic can be bypassed | Keep; add result-grounded reporting from the engine |
| Provider fallback | `sunday/ai/providers.py` | VERIFIED (tests with mocks) | Model IDs in `.env.example` unverified; Ollama undocumented | Document Ollama; model-health check |
| Multi-step planning | — | PLANNED (not present) | — | Phase 2 |
| Reference resolution ("that file") | — | PLANNED | — | Working memory + entity tracker (Phases 2–3) |
| Clarifying questions | Ad hoc | PARTIAL | No general mechanism | Planner asks when required args are missing |

## C. Memory

| Capability | Existing implementation | Actual status | Limitations | Upgrade |
|---|---|---|---|---|
| Conversation history | `chat_history.json` | VERIFIED basic | Plain JSON rewritten each turn; 6 turns used | SQLite store + summaries |
| Contacts/birthdays/relationships/facts/items | `plugins/memory/skills.py` (SQLite) | UNTESTED beyond unit tests | Structured tables, not retrievable by meaning; no dedupe/contradiction logic | Migrate into unified memory (Phase 3) |
| Encrypted document vault | same plugin | UNTESTED | PBKDF2 200k iterations (modern guidance is higher — verify current figure); passphrase handling needs review | Raise iterations, add lockout and tests |
| Profiles | `plugin_data/<plugin>/profiles/<id>` | PARTIAL | Profile handling exists in `PluginContext`; no user-facing management proven | Profile-scoped memory service |
| Long-term extraction/retrieval | — | PLANNED | — | Phase 3 |
| Backups | — | PLANNED | — | Phase 3 |

## D. Agents

| Capability | Existing implementation | Actual status | Limitations | Upgrade |
|---|---|---|---|---|
| Agent profiles (12) | `agents/*/agent.json`, `sunday/agents/__init__.py` | VERIFIED (tests) | Data only | Add tool allowlists, permissions, result contract |
| Sunday | main flow | PARTIAL | Coordinator in name only | Becomes planner/coordinator |
| Chrono (planning/time) | owns 103 tools | VERIFIED as owner | Owns far too much (calendar, reminders, notes, household, cooking…) | Split ownership across agents |
| Echo (communication) | 5 mail tools | PARTIAL | Mail needs Google OAuth setup | Draft/triage workflows |
| Scout (research) | 1 tool (`search_web`) | PARTIAL | Opens a browser search; does not fetch/read/summarise | Real research tools (Phase 6) |
| Pilot (computer) | 7 tools | PARTIAL | Chrome only; no files | Phase 5 |
| Forge (coding) | 2 tools | PARTIAL | No code/Git tools | Phase 5/6 |
| Atlas (maps/travel) | 3 tools | PARTIAL | Uses free OpenStreetMap services; usage-policy limits | Keep; add caching |
| Aegis, Guardian, Ledger, Nova, Radar | 0 tools | PLANNED (profile only) | Persona only | Phase 6 — real scoped tools or mark "not available" in the HUD |

## E. Voice

| Capability | Existing implementation | Actual status | Limitations | Upgrade |
|---|---|---|---|---|
| Wake word | openWakeWord "hey jarvis" | UNTESTED here (hardware) | Only a pretrained phrase; "Sunday" has no model | Optionally train/obtain custom word later |
| STT | Google web recognizer; optional Groq Whisper | SETUP / online | Not local, no offline; Groq may cost money (README already warns) | `faster-whisper` or Vosk locally (Phase 4) |
| VAD | SpeechRecognition energy threshold | PARTIAL | Crude | Silero VAD or WebRTC VAD |
| TTS | Piper + SAPI fallback | UNTESTED here (hardware) | Voice models are not in the zip (only JSON) | Keep |
| Barge-in/interrupt | `interrupt_speech`, "stop" | PARTIAL | Wake-word interrupt while speaking not verified | Phase 4 |
| Continuous conversation | `assistant_sleeping` state exists | UNTESTED | Follow-up window behaviour unverified | Phase 4 |
| Mic privacy | Mute, privacy plugin | UNTESTED | — | Clear HUD indicator, hardware-mute detection |
| Offline operation | — | PARTIAL | Chat and STT both need internet | Local STT + Ollama |

## F. Computer control

| Capability | Existing implementation | Actual status | Limitations | Upgrade |
|---|---|---|---|---|
| Launch/focus/close Chrome | `plugins/apps/actions.py` | UNTESTED here (Windows) | One allowlisted app | Config-driven allowlist |
| Volume | pycaw | UNTESTED here | — | — |
| Screenshot | tool exists | UNTESTED here | Saves an image; does not interpret it | Phase 5 (optional OCR) |
| Shutdown/restart | `plugins/system` | UNTESTED here | Confirm-gated | Keep, add 10 s cancel window |
| File search/read/write/organise | — | PLANNED | — | Phase 5 |
| Browser tab control | — | PLANNED | — | Phase 5 |
| Screen understanding | — | PLANNED | — | Phase 5 (OCR first, vision model optional) |
| Approved commands | — | PLANNED | — | Phase 5 (named command templates only) |

## G. Developer capabilities

| Capability | Existing implementation | Actual status | Upgrade |
|---|---|---|---|
| Read/search a codebase, run tests, Git, edit with approval | — | PLANNED | Phases 5–6 (Forge toolset) |

## H. Productivity plugins (the 18 packages)

I did not execute each tool. Their unit tests pass in my sandbox, and the status report says 93 of the first 100 catalogue entries ran in the harness. Treat them as **UNTESTED in real use** but **VERIFIED at unit level**:

`apps`, `briefings`, `calendar` (Google Calendar optional; local cache), `cooking`, `core`, `habits`, `health_reminders`, `household`, `mail` (Gmail OAuth, SETUP), `maps` (OpenStreetMap services), `memory`, `notes` (older), `personal_notes`, `privacy`, `reminders` (location reminders are HARDWARE-limited), `system`, `tasks`, `utilities` (thesaurus uses a free web API with no key; the fallback dictionary is tiny).

## I. UI

| Capability | Existing | Status | Notes |
|---|---|---|---|
| WebView HUD (HTML/CSS/JS) | `ui/`, `sunday/ui_bridge/` | UNTESTED here (needs WebView2) | Screenshots in `ui/screenshots/` show the design intent, not proof of function; fonts are properly licensed (OFL) |
| Tk fallback | `gui.py` | UNTESTED here | — |
| HUD approval buttons | — | PLANNED | Needed by Phase 2 |
| HUD task/plan panel | — | PLANNED | Needed by Phase 2 |

## J. Dead, duplicate or unused

- `legacy/` (not used by `gui.py`); root stubs; `notes` vs `personal_notes`; `bat_*.txt`, `gui_err.log`, `PHASE2_PROMPT.md`.
- `SUNDAY_USE_TOOL_CALLING` is in `.env.example` but I found no use of it in `sunday/` — verify before relying on it.
- `requirements.txt` lists `google-*` packages (needed for Calendar/Mail only if used), `holidays`, `cryptography` (used), unpinned versions apart from `openwakeword==0.4.0`. Pin versions after Phase 0.
