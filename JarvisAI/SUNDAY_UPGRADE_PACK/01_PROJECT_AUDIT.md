# 01 — PROJECT AUDIT

Source examined: the uploaded archive. Dates in the archive run 6–19 Dec 2026.

## 1. What the project is, in numbers

| Item | Finding |
|---|---|
| Python files | 111 (including 6 legacy files and tests) |
| Plugin packages | 18 active (+ `_template`) |
| Declared tools | 122 |
| Tool risk levels | 115 `safe`, 3 `confirm`, 4 `dangerous` |
| Agent profiles | 12 (`agents/*/agent.json`) |
| Capability catalogue | 1,000 entries in `list.txt` (10 sections × 100); 122 tools exist |
| Tests | 125 passing in my Linux sandbox (see start file for caveats) |
| Largest files | `runtime.py` 2,661 lines; `hud.js` ~79 KB; `gui.py` ~64 KB; `local_parser.py` 880 lines |
| Differences from your brief | There is no `sunday/memory/`, and `sunday/agents/` holds only the profile loader. Agents are JSON data, not code. |

Important consequence: **of 1,000 catalogue entries only 122 tools are built.** The catalogue is a wish list. The status report covers only entries 1–100.

## 2. Architecture map (as the code actually behaves)

### 2.1 Startup flow
`Start_Sunday.bat` creates `.venv` if missing, installs requirements, copies `.env.example` to `.env` if needed, downloads the default Piper voice, warns if no AI key is set, then runs `gui.py`.
`gui.py` is the launcher and supervisor. It starts the assistant (`assistant1.py`, a thin wrapper that swaps itself for `sunday/core/runtime.py`) and the HUD (`sunday/ui_bridge/host.py`, a pywebview window) as **separate processes**, and talks to them through folders of JSON files.
`runtime.main()` then: loads config and settings, builds the provider router, builds the plugin manager, loads plugins and agents, initialises TTS (Piper, falling back to Windows SAPI / pyttsx3), initialises speech recognition and the wake-word model, picks a microphone, runs a self-test (mic, wake model, STT reachability, TTS), and enters the listening loop.

### 2.2 Voice flow
Wake word (openWakeWord model "hey jarvis", threshold 0.5–0.6) → short chime → capture command with the `SpeechRecognition` library → Google online STT (optionally Groq Whisper) → text goes to the same entry as typed text → reply is spoken by Piper (or SAPI) and the HUD status changes through `listening → recognizing → thinking → speaking`. Speech can be interrupted (`interrupt_speech`). The mic can be muted (privacy mute).

### 2.3 Conversation flow
`_process_user_command` → decides which agent is addressed ("Echo, …" or an active agent) → writes a "processing" entry to `chat_history.json` → `handle_system_command` (built-in commands, confirmations, tool dispatch) → if no tool matched, `chat_with_ai` → answer is shortened for speech, spoken, and appended to history.
Context given to the model: the **last 6 user/assistant turns** (`SUNDAY_MEMORY_TURNS`), plus a system prompt listing enabled powers. Specialists keep their own in-process list of 6 turns that disappears on restart.

### 2.4 Tool-classification flow
1. `local_tool_intent` — hard-coded regexes in `runtime.py` for ~15 everyday commands (time, date, Chrome, search, volume, screenshot, shutdown, email).
2. `parse_local_tool_intent` (`local_parser.py`) — ~600 lines of regex rules for the plugin tools, including date/time/duration parsing.
3. Match on a tool's `examples` text.
4. If nothing matched: `classify_tool_intent` sends the model a compact list of **all** enabled tools and asks for strict JSON naming at most **one** tool, with a 2.5 s timeout. Arguments are validated against the tool's schema.
5. If no tool: normal chat.

### 2.5 Tool-execution flow
Tool chosen → if `requires_confirmation` → a single global `pending_confirmation` slot is set, the HUD shows a confirmation, Sunday asks aloud, and only a **spoken** "yes" within the time limit runs it (a typed "yes" is deliberately refused) → `registry.run(...)`. The registry checks kill switch, enabled state, confirmation flag, validates arguments against JSON schema, calls the plugin function, records an activity entry, and returns **only the speech string**.

### 2.6 Plugin-loading flow
`PluginManager.reload` scans `plugins/*/plugin.json`, validates manifests (`manifest.py`), checks declared requirements (pip modules, environment variables, OS), imports the plugin module, registers each tool as a `ToolSpec` (name, schema, risk, permissions, examples, owner agent), wires schedulable jobs, and keeps per-plugin and per-agent enablement plus a global kill switch in `sunday_settings.json`. Plugin code receives a `PluginContext`: scoped storage directory, speak, notify, schedule job, settings, active profile.

### 2.7 Agent-routing flow
An agent is a JSON profile: name, role, persona, colour, voice, model preference, "sections" of the catalogue it owns and optional plugin list. Each tool has an owner agent, taken from its plugin manifest or inferred from sections. The user addresses an agent ("Pilot, …") or switches active agent; the agent changes the **persona prompt, voice and short memory**. It does **not** change which tools the classifier can see: `registry.definitions()` returns all enabled tools. There is no delegation, no agent-to-agent hand-off and no structured results.

### 2.8 Memory and persistence flow
| Data | Where | Notes |
|---|---|---|
| Chat history | `chat_history.json` (project root) | Plain JSON, rewritten each turn, cleared by "clear session" |
| Specialist memory | RAM only | Lost on restart |
| Settings | `sunday_settings.json` | Includes enabled plugins, agents, active profile |
| Plugin data | `plugin_data/<plugin>/profiles/<profile>/*.db` | SQLite per plugin and per profile |
| Contacts, birthdays, relationships, facts, item locations, document expiry, encrypted vault | memory plugin's SQLite | `facts` is a key/label/value table; vault uses PBKDF2-SHA256 (200,000 iterations) + Fernet |
| Scheduled jobs | `scheduled_jobs.json` | JSON, background thread |
| Plugin activity | `plugin_activity.json` | Last results per tool |
| Provider cool-downs | `provider_cooldowns.json` | After HTTP 429 |
| HUD events/status | `sunday_status.json`, `sunday_events.jsonl` | IPC with the HUD |

There is **no unified memory**: nothing extracts facts from conversation, nothing retrieves relevant memories into the prompt, nothing deduplicates or updates, nothing separates conversation from long-term facts.

### 2.9 GUI ↔ backend communication
File-based IPC. The runtime writes status (atomic replace) and appends events; the HUD process reads them and writes commands into directories (`sunday_commands/`, `sunday_window_commands/`, `sunday_hud_control/`) as small JSON files that the runtime/launcher polls. It works and is decoupled, but it is polling-based and has no schema versioning.

### 2.10 Background scheduling
`JobScheduler` (thread) holds jobs in `scheduled_jobs.json`, wakes at the next due time (max 60 s), removes the job, then runs the plugin tool through the registry. Reminders, recurring reminders, habits and health reminders use it.

## 3. What genuinely works (evidence-based)

1. **Plugin framework quality is good.** Manifests with schemas, strict argument validation, declared permissions, enablement, kill switch, activity log, health checks and a template. This is the foundation to keep.
2. **Safety instincts are present.** All subprocess calls use argument lists (no `shell=True`); the app launcher is an allowlist (currently Chrome only); calculator uses an AST evaluator instead of `eval`; shutdown/restart, trash/send email and window-close need confirmation; email content is summarised by a tool-less model request; a guard (`_enforce_no_fake_action_reply`) blocks replies that claim an action happened when no tool ran.
3. **Provider router** handles ordered fallbacks, timeouts, 429 cool-downs and an optional Ollama endpoint already (`OLLAMA_HOST`, `OLLAMA_MODEL` exist in the code and `.env.example`, though not in the README table).
4. **Voice loop** has a startup self-test, mic selection that avoids virtual devices, interruptible speech and privacy mute.
5. **Tests**: 125 pass; plugin-level tests exist for each plugin.
6. **Secrets**: none committed; `.gitignore` covers `.env`, personal data and tokens.

## 4. What is incomplete, weak or fragile

### 4.1 Structural
- **Monolithic, global-state runtime.** ~100 module-level variables (`pending_confirmation`, `active_agent_id`, `is_speaking`, `agent_memories`, …) mutated with `global` from many functions, across threads. Test code resets these by hand. Any concurrency (a planner running while the user speaks) will conflict.
- **Audio imports at module import time**, so even logic tests require `SpeechRecognition` and `pyttsx3`.
- **`assistant1.py` replaces itself in `sys.modules`** with the runtime. Convenient for tests, but obscure.
- **Duplicate/legacy code:** the `legacy/` directory (6 files, ~100 KB) is documented as unused; root-level stubs `audio_devices.py`, `providers.py`, `hud.py`, `hud_bridge.py`, `tools/` re-export new modules; `plugins/notes` plus `plugins/personal_notes` overlap in purpose; `plugins/core/actions.py` and `sunday/plugins/skills.py` / `plugins/*/skills.py` represent two plugin styles (action-style and skill-decorator style).
- **Stray files to remove from the project root:** `bat_err.txt`, `bat_out.txt`, `gui_err.log`, `list.txt` is data (keep, but move to `docs/`), `PHASE2_PROMPT.md` (an old prompt).

### 4.2 Intelligence
- **Routing is regex-first.** ~600 lines of rules in `local_parser.py` plus rules in `runtime.py`. This is fast and predictable, but brittle ("Search my personal notes for Project Alpha" is hijacked by the web-search rule; see doc 03).
- **One tool per request.** The classifier returns a single tool; the result is spoken; nothing is fed back. No multi-step plans exist anywhere.
- **Hard-coded canned replies** inside `chat_with_ai` ("capital of india", "where are you now", "how can i help you", "test mode") bypass the model. These violate your own rule against hard-coded responses and should be removed.
- **Short context.** 6 turns, no summarisation, no retrieval.
- **Agents do not scope tools.** The classifier receives every enabled tool whatever agent is active. 103 of the 122 tools are owned by Chrono; Forge owns 2, Scout 1, Atlas 3, Echo 5, Pilot 7; **Aegis, Guardian, Ledger, Nova and Radar own none.** Five of twelve agents are currently persona + voice only.
- **No file, browser-automation, screen-reading, code, or Git tools exist.** Pilot's real capabilities are: launch/focus/close Chrome, volume, screenshot, shutdown, restart.

### 4.3 Reliability
- `registry.run()` returns only the speech string; **structured results are discarded** by the main path, which an agent loop needs.
- `spoken_confirmation` is a plain boolean argument — any in-process caller can pass `True`. The prompt shown to the user is built from a hard-coded `if/elif` chain in `handle_system_command`, not from the tool's own description. Only one confirmation can be pending, and only voice can confirm (HUD or text users cannot approve).
- **Scheduler deletes a job before running it.** A crash or failure during execution loses the job; there is no retry or "missed while off" handling beyond running everything overdue at startup.
- **Status file writes use `open(..., 'w')` without an explicit encoding** — on Windows this uses the legacy code page and can break on non-ASCII text.
- **Event log growth:** `sunday_events.jsonl` is append-only; rotation was not found. Verify.
- **Online dependencies for core loop:** Google STT by default means voice stops working offline; the model chain needs keys and the internet.
- **Time budget of 12 s with a 2.5 s classifier** is tight on free providers; any slow answer becomes "Sorry, I didn't get a reply."

### 4.4 Documentation drift
- README says wake threshold default `0.5`, your settings file holds `0.6` (fine, but be aware).
- The Ollama provider exists but is undocumented.
- `docs/AGENTS.md` says agents are "specialists"; in code they are profiles.
- `docs/POWERS_STATUS.md` was generated 19 Dec 2026 and the `reminders` plugin changed the same day.

## 5. Gap between current Sunday and your vision

| Your vision | Today | Gap size |
|---|---|---|
| Natural conversation, context, references like "that file" | 6-turn window, no entity tracking | Large |
| Real memory | Contacts/facts tables, no extraction/retrieval | Large |
| Plan → act → inspect → recover | Single-shot tool call | Very large (core of the upgrade) |
| Specialist agents | Profiles; 5 of 12 own zero tools | Large |
| Computer control | Chrome launch/focus/close, volume, screenshot | Very large |
| Voice: continuous conversation, VAD, offline | Wake word each time, Google STT | Medium |
| Coding assistance | Nothing | Very large (new capability) |
| Safety and permissions | Good foundations, single global confirmation | Medium |
| Tests and observability | Good plugin tests, no runtime/voice/e2e tests | Medium |

## 6. Recommendation in one paragraph

Keep the plugin registry, manifests, scheduler, provider router, HUD and voice stack. Put a **new orchestration layer between the runtime and the registry**: a task engine that holds plan state, calls tools through an upgraded registry that returns structured results, and asks a **central approval manager** for permission. Add a **unified memory service** behind a narrow interface. Make agents real by giving each a tool allowlist, a permission scope and a structured result contract. Extract voice into its own testable module. Add file, browser and developer toolsets as ordinary plugins, so they inherit every existing safety mechanism. See `05_TARGET_ARCHITECTURE.md`.
