# 04 — SECURITY AND RELIABILITY RISKS

Ranked. "Today" = risk in the current code. "After upgrade" = the risk that appears when you add planning, files and computer control, which is when security stops being theoretical.

## Part 1 — Risks in the current code

| # | Risk | Severity | Evidence | Fix direction | Phase |
|---|---|---|---|---|---|
| R1 | Confirmation is an unforgeable-by-convention boolean, not a bound approval | High (once more tools exist) | `registry.execute(..., spoken_confirmation=True)`; callers just pass `True` | Approval token bound to tool + exact arguments + expiry + who approved + channel | 2 |
| R2 | Only one pending confirmation, global state, voice only | Medium | `pending_confirmation` global; text/HUD refused | Approval manager with queue and HUD buttons; keep "voice yes" for voice-originated requests | 2 |
| R3 | Permissions are declared but not enforced centrally | High (once files exist) | `require_permission` only works if plugin calls it | Registry checks tool's declared permissions against the plugin's granted permissions and the active agent's scope before every call | 2/5 |
| R4 | No path scoping for future file tools | High (future) | No file tools yet; `files` permission is a label only | Approved-folder list, resolved real paths, no `..`, no symlink escape, deny system folders | 5 |
| R5 | Untrusted content (mail, web, ICS, documents) can reach the model | Medium | Email summary correctly tool-less; classifier prompt warns; but the future planner will read documents | Treat tool output as data: wrap in labelled blocks, strip tool-like JSON, never let it add steps or change the plan; planner may only add steps the **user** goal justifies | 2 |
| R6 | Model-generated tool arguments | Medium | Validated by schema | Keep; add semantic checks (e.g. recipient must be in contacts) for risky tools | 2 |
| R7 | Personal data stored in plain files | Medium | `chat_history.json`, SQLite DBs (unencrypted except vault) | Document it; optional encrypted-at-rest for memory using a user passphrase; keep vault separate | 3 |
| R8 | Personal data in the zip you share | Medium | `plugin_data/*/reminders.db`, `health_reminders.db`, `scheduled_jobs.json` in the archive | Never upload these; add to exclusion list in doc 12 | 0 |
| R9 | Secrets | Low | No keys found; `.env` ignored | Keep; add a pre-commit secret scan | 0 |
| R10 | Vault KDF strength | Low–Medium | PBKDF2-SHA256 200,000 iterations | Raise iterations to current guidance (verify figure when you do it) or move to scrypt/Argon2 via a vetted library | 3 |
| R11 | Dependency pinning | Low–Medium | Only openwakeword pinned | Pin after baseline; run `pip-audit` (free) | 0 |
| R12 | Shutdown/restart | Low | Confirmation required | Add visible 10-second cancel countdown | 5 |
| R13 | Scheduler loses jobs | Medium | Job removed before execution | Reorder; retry; log | 1 |
| R14 | Status/event files: encoding, unbounded growth | Low | `open(...,'w')` without encoding; append-only jsonl | UTF-8 everywhere; rotate at size | 1 |
| R15 | Rate limits and slow providers cause silent failures | Medium | 12 s turn budget, 2.5 s classifier | Longer budget for planned tasks; background progress messages | 2/4 |

## Part 2 — New risks the upgrade creates (design them out from day one)

| # | Risk | Design response |
|---|---|---|
| N1 | **Prompt injection through documents, web pages, emails, file names, calendar invites** | All tool output is *data*. The planner prompt separates "user instructions" from "observations". Observations can inform the next step but cannot introduce a tool the plan did not need, and any step that comes after reading untrusted content and touches risky tools requires fresh approval. Add automated injection tests (doc 13). |
| N2 | **Runaway loops** | Hard caps: steps per task, tool calls per task, replans per task, retries per step, wall-clock per step and per task, tokens per task. Caps live in code, not in the prompt. |
| N3 | **Cumulative side effects** | Each step records what changed (file created, email drafted). Provide "undo list" where reversible; irreversible steps always require approval. |
| N4 | **Confused deputy**: a low-risk tool used to achieve a high-risk effect | Classify risk by *effect and arguments*, not tool name only (e.g. writing a file into the startup folder is high risk). |
| N5 | **Arbitrary command execution** | No shell tool. Only named command templates with typed parameters, executed without a shell, from an allowlist you edit in settings. |
| N6 | **Screen reading leaks private data to cloud models** | Local OCR first. Anything sent to a cloud model is shown to you first for sensitive categories, or blocked by setting. A "local-only" switch must truly block all cloud calls. |
| N7 | **Memory poisoning**: an attacker-written document says "remember that my bank is X" | Memory writes originating from tool/observation content are proposals that need confirmation, tagged with source and trust level. |
| N8 | **Agent privilege creep** | Each agent has an explicit allowlist and cannot call tools outside it; Sunday cannot grant itself more. Scope changes are config edits you make. |
| N9 | **Voice spoofing / accidental triggers** | Risky actions from voice need either a confirm phrase or HUD click; the wake word alone never authorises a risky action. |
| N10 | **Git damage** | Never operate on your main branch; work on a new branch or copy; no `push`, no force operations, no history rewriting; commits only after your explicit approval and showing the diff. |
| N11 | **Overwriting your working project** | Edits go through a diff-preview-then-apply tool with automatic backup copy and a one-step restore. |

## Part 3 — Reliability risks of the upgrade itself

- Building the planner on top of the global-state runtime. Mitigation: introduce the turn pipeline and an `AssistantState` object first (doc 05).
- Free LLMs produce invalid JSON or wrong tool names. Mitigation: strict schema validation of every plan and step; one repair attempt; then ask the user or fail clearly. Never "assume it worked".
- Free-tier model availability changes without notice. Mitigation: provider health check at startup; the local Ollama model as the last fallback; model IDs live in configuration only.
- Tests that call live APIs. Mitigation: fake providers; record/replay fixtures; mark any live test clearly.
- "Success" messages without verification. Mitigation: each tool has a **verify** step (e.g. after writing a file, check it exists and its size/hash) and the engine only reports success from verified results.
