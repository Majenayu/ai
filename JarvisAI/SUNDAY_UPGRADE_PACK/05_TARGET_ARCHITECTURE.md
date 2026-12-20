# 05 — TARGET ARCHITECTURE

Principle: **evolve, don't rewrite.** Keep the plugin registry, manifests, scheduler, provider router, voice stack and HUD. Add a small number of new modules with narrow interfaces. This is a desktop assistant, so it stays a **single Python process (plus the existing HUD process)** — no microservices, no message brokers, no web servers beyond what exists.

## 1. Component map

```
            ┌────────────────────────── HUD (existing WebView) ───────────────────────────┐
            │  chat · status · confirmations · NEW: plan/progress panel · approve buttons │
            └───────────────▲──────────────────────────────────────────────┬──────────────┘
                            │ status/events (existing file IPC, kept)      │ commands, approvals
                            │                                              ▼
 Voice I/O ─► Turn Pipeline (NEW, thin) ─► Dialogue Manager (NEW) ─► Intent Router (existing parser + model)
 (existing,      │                              │                          │
  extracted)     │                              ▼                          ▼
                 │                     Memory Service (NEW)        Fast path: single tool
                 │                              │                  Slow path: Task Engine (NEW)
                 │                              ▼                          │
                 │                        SQLite memory store              ▼
                 │                                               Planner (NEW, model + validator)
                 │                                                       │
                 │                                    Executor (NEW) ◄───┤ Task State Store (NEW)
                 │                                         │             │
                 │                                         ▼             │
                 │                      Approval Manager (NEW) ◄─ Policy Engine (NEW)
                 │                                         │
                 │                                         ▼
                 └──────────────────────────────► Tool Registry (existing, upgraded)
                                                           │
                         plugins/ (existing 18) + NEW plugins: files, browser, screen, dev, research
                                                           │
                                       Specialist Agent definitions (existing JSON, extended)
                                       Scheduler (existing) · Audit Log (NEW) · Provider Router (existing)
```

## 2. New and changed modules (names are proposals; keep them under `sunday/`)

| Module | Responsibility | Replaces / wraps |
|---|---|---|
| `sunday/core/state.py` | One `AssistantState` object holding what is now ~100 module globals (mode, mute, active agent, pending items, turn id). Accessed through methods, protected by a lock. | Globals in `runtime.py` |
| `sunday/core/pipeline.py` | The turn pipeline: *input text → context → route → act → reply*. Pure logic with injected dependencies (speaker, provider, registry), so it can be tested without a microphone. | `_process_user_command`, `handle_system_command` |
| `sunday/voice/…` | Split from runtime: `wake.py`, `stt.py`, `tts.py`, `vad.py`, `session.py` (listening state machine). Each behind an interface so tests use fakes. | Voice functions in `runtime.py`, `voice/manager.py` |
| `sunday/dialogue/` | Context assembly: recent turns, summary, retrieved memories, active task, resolved references. Decides *answer / ask / act / plan*. | `chat_with_ai`, `build_system_prompt` |
| `sunday/memory/` | Memory service (doc 07). | Memory plugin tables (migrated, not deleted) |
| `sunday/engine/` | Planner, validator, executor, task store, step results, retries, cancellation (Phase 2). | New |
| `sunday/security/` | Policy engine, approval manager, path scopes, audit log, untrusted-content wrapper (doc 06). | Boolean `spoken_confirmation`, global `pending_confirmation` |
| `sunday/plugins/registry.py` | Keep. Add: structured results kept, `execute()` becomes the main path, approval token argument, permission/scope checks, per-tool `verify` hook, per-tool `confirm_text`. | Existing |
| `sunday/agents/` | Keep the loader. Add: allowlists, permission scopes, result contract, delegation entry point. | Existing |
| `plugins/files`, `plugins/browser`, `plugins/screen`, `plugins/dev`, `plugins/research` | New toolsets as ordinary plugins (manifest + handlers), so they get validation, permissions, kill-switch and logs for free. | New |

## 3. The two execution paths

**Fast path (keep it — it is why Sunday feels quick):** a one-step request that the local parser or classifier maps to a single tool ("what time is it", "set volume to 30"). Latency stays as today. Risky tools still go through the approval manager.

**Slow path (new):** anything that needs more than one step, depends on a prior result, or is ambiguous. The Task Engine plans, executes step by step, feeds results back, replans within limits, and reports.

The router decides with simple, explicit signals first (multiple verbs, "then", "and save it", references to files, words such as "find … and …"), then a model check. When unsure it prefers the fast path and asks a clarifying question rather than inventing a plan.

## 4. Task Engine essentials (Phase 2 detail is in `phases/PHASE_2`)

- **Plan** = ordered list of steps; each step names a tool (or agent), its arguments (possibly referring to earlier results), expected outcome, and a risk class computed by the policy engine.
- **Executor** runs one step at a time. After each step it records a structured result (ok / error / data / what changed), runs the tool's verify hook, and passes a **bounded summary** of the result to the planner.
- **Replanning** is allowed only when a step fails or a result contradicts the plan. Limited count.
- **State machine** per task: `planned → awaiting_approval → running → (step_succeeded | step_failed → retry | replan | blocked) → completed | failed | cancelled`.
- **Checkpoints** are written to SQLite after every step, so a crash or restart can resume or cleanly report.
- **Limits** (all enforced in code, all configurable): max steps, max tool calls, max replans, retries per step, timeout per step, wall-clock per task, max output size kept per step.
- **Cancellation**: a token checked between steps and passed to long tools; "stop" by voice or HUD cancels the task, stops speech, and reports what was done.
- **Reporting** is generated from the step records, never from the model's opinion: *done*, *skipped*, *failed with reason*, *remaining*.

## 5. Where free local models fit

Tasks like routing and summarising can use a small local model through Ollama (already supported by the provider router). Planning quality depends heavily on model size, so make the planner's contract strict and simple: short plans (≤ 8 steps), JSON only, schema-validated, one repair attempt. See doc 09 for resource needs.

## 6. How existing Sunday modules fit

| Existing | Fate |
|---|---|
| `plugins/*`, manifests, `PluginContext` | **Keep.** Add fields; do not remove any plugin. |
| `registry.py` | **Keep + upgrade.** |
| `scheduler.py` | **Keep**; fix job loss; allow a job to start a task. |
| `providers.py` | **Keep**; add role-based model choice (classifier / planner / chat) and a health probe. |
| `local_parser.py` | **Keep** as the fast path; fix ordering; add tests; later move rules to data tables. |
| `runtime.py` | **Shrink gradually**: extract state → voice → pipeline; keep `main()` as a thin start-up. `assistant1.py` stays as a compatibility wrapper. |
| `gui.py`, `ui/`, `ui_bridge/` | **Keep**; add plan/progress panel and approve/deny controls using the existing event channel. |
| `agents/*.json` | **Keep**; extend schema (backwards compatible). |
| `legacy/`, root stubs | Move to an `archive/` folder only after Phase 0 tests pass; do not delete in one step. |
| `sunday/qa/powers.py` | **Keep**; extend with a NEEDS SETUP state; add tests for the engine. |

## 7. Compatibility rules

1. Every new manifest field is optional with a safe default.
2. `registry.run()` keeps returning speech text; add `execute()`-based paths alongside.
3. Old `chat_history.json` is read once and imported into the new store; keep the file until you confirm the import.
4. Settings files gain keys; never rename or drop existing ones in the same release.
5. Each milestone must leave `Start_Sunday.bat` working.
