# 08 — SPECIALIST AGENT SPECIFICATIONS

## 1. What "agent" must mean

Today an agent is a JSON profile (persona, voice, colour). After Phase 6 an agent is:
1. **Responsibilities** — what it is for, in a sentence.
2. **Tool allowlist** — the only tools it may call (enforced by the registry, not by prompt).
3. **Permission scope** — max risk class and folders/apps/sites it may touch.
4. **Task interface** — it receives a structured task from Sunday, executes within limits, and returns a structured result.
5. **Boundaries** — what it must refuse or hand back.
6. **Measurable usefulness** — a small test set per agent that must pass.

**Sunday is always the coordinator.** Specialists never talk to each other directly and never talk to you unless Sunday hands the conversation over; they return results to Sunday.

## 2. Contract

**Task in:** goal, inputs (resolved entities), constraints (time/step limits, folders), what a good result looks like, and the parent task id.
**Result out:** status (done / partial / failed / needs-input / refused), summary (≤ 3 sentences), structured output (e.g. list of files, a draft's id), evidence (what tools ran and what they returned), what changed, what remains, and any questions.
Results from specialists are *untrusted data* for the planner in the same way tool outputs are, but their claims of success must be backed by evidence records.

Implementation approach (keep simple): an agent run is the **same Task Engine**, started with the agent's allowlist, limits and persona prompt. No second framework. Specialists use the model through the same provider router, optionally with a different model preference (the existing `model_preference` field).

## 3. Current state and target per agent

| Agent | Today (verified) | Target responsibilities | Tools (existing → needed) | Max risk | Success test (examples) |
|---|---|---|---|---|---|
| **Sunday** | Main chat + router | Understand, plan, delegate, report, ask permission | Planner, memory, delegate | n/a (gated per tool) | Multi-step goals complete with a verified report |
| **Chrono** (time & planning) | Owns 103 tools | **Keep:** calendar, reminders, tasks, habits, briefings, notes. **Give away:** household, cooking, health to Nova; contacts/memory to Sunday-memory | calendar, reminders, tasks, habits, briefings, personal_notes | confirm (reschedule) | Schedule + conflict check + reminder in one request; daily briefing from real data |
| **Echo** (communication) | 5 mail tools | Triage mail, summarise safely, draft replies, never send without approval | mail (list/read/summarise/draft/send/trash) | dangerous (send/trash) | Draft reply to a sample email; injection email is summarised, not obeyed |
| **Scout** (research) | `search_web` opens a browser | Search → fetch pages → extract → compare → cite → summarise with uncertainty | NEW `research` plugin: web search API-free options, page fetch with size/time limits, text extraction, local cache | low | Answer a question with ≥ 2 fetched sources and stated confidence; refuses injected instructions in a page |
| **Pilot** (computer) | Chrome launch/focus/close, volume, screenshot, shutdown/restart | Open/focus/close approved apps, file operations in approved folders, screenshots + OCR, browser tabs, approved commands | `apps`, `system`, NEW `files`, `screen`, `browser`, `commands` | dangerous (needs approval) | Find a file, copy it into the project folder, verify by hash |
| **Forge** (coding) | 2 tools (generic) | Read/search code, run approved tests, explain failures, propose diffs, apply with approval, Git read ops; commit with approval | NEW `dev` plugin: `project_open`, `search_code`, `read_file`, `run_tests`, `show_diff`, `apply_patch (confirm)`, `git_status/diff/log`, `git_commit (confirm)` | confirm | Fix a seeded failing test on a branch copy; never touches main |
| **Atlas** (maps/travel) | 3 maps tools (OpenStreetMap-based) | Geocode, route estimate, travel checklist, saved places | `maps` + calendar read | low | Route and ETA between two saved places, with cache |
| **Ledger** (finance) | 0 tools | Local, privacy-first finance: expense log, budgets, bill reminders, currency conversion (existing utilities), simple summaries from CSV | NEW `ledger` plugin on local SQLite/CSV | low (read), confirm (export) | Import a CSV, monthly summary, flag duplicates; **no investment advice, no bank logins** |
| **Nova** (home, learning, creative) | 0 tools | Household/cooking/health reminders (moved from Chrono), study plans, flashcards, drafting | `household`, `cooking`, `health_reminders`, NEW `learning` | low | Weekly meal plan → shopping list → reminder |
| **Radar** (tracking, own things) | 0 tools | Monitors you configure: file changes in a folder, disk space, long-running task status, package/delivery numbers you enter, website up/down for your own sites | NEW `monitor` plugin using scheduler | low | A watch on a folder reports new files; a long job's progress is reported |
| **Aegis** (security of your own system) | 0 tools | Defensive hygiene on **your own PC**: check Windows Update/Defender status through documented built-in interfaces, review startup items, scan a folder's file hashes against a list you supply, check password-reuse hints locally, review Sunday's own config | NEW `hygiene` plugin: **read-only** reports | low (read-only) | Report-only; no scanning of others, no offensive tooling, no exploit code |
| **Guardian** (safety) | 0 tools | Personal safety helpers: emergency contact list, check-in timer, "share my plan" message drafts, safety information pointers | contacts, reminders, mail draft (approval) | confirm for any outgoing message | Check-in timer fires; message drafted, **never auto-sent**; clear disclaimer that Sunday is not an emergency service and cannot call emergency numbers |

Boundaries worth writing down in each profile: Aegis is defensive and local-only; Guardian does not contact authorities by itself; Ledger gives information, not financial advice; Forge works on branches/copies; Pilot never runs free-form commands; Echo never sends without approval.

## 4. Re-balancing tool ownership (Phase 6 task)

Current distribution: Chrono 103, Pilot 7, Echo 5, Atlas 3, Forge 2, Scout 1, Sunday 1, five agents 0. Assign each existing plugin to the agent whose responsibility fits, using the manifest `agent` field (already supported):
- calendar, reminders, tasks, habits, briefings, personal_notes → Chrono
- household, cooking, health_reminders → Nova
- memory (contacts, birthdays, vault) → Sunday-owned "memory/people" tools (Chrono as fallback)
- privacy → Aegis (mic privacy) + Sunday for the global mute
- utilities → split by tool (calculator and converter to Sunday; thesaurus to Nova; clipboard to Pilot)
- mail → Echo; maps → Atlas; apps/system → Pilot; core → Sunday

Do this with a table-driven check: a test asserting every tool has exactly one owner and no agent owns more than a set share.

## 5. HUD honesty

Any agent with zero tools must show "Planned — no tools yet" in the HUD instead of appearing fully available. Never present a profile as capable when it is not.

## 6. Measuring usefulness

Each agent ships with 5–10 scenario tests (inputs, expected tool calls, expected result fields) plus 2 refusal tests and 1 injection test. Track pass rate in `docs/AGENT_SCORECARD.md` produced by a script, not by hand.
