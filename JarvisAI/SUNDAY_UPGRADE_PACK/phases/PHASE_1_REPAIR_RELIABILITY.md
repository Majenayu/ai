# PHASE 1 — REPAIR EXISTING RELIABILITY

**Goal:** fix real defects, correct inaccurate tests, and harden what exists. Behaviour must stay backward compatible.
**Prerequisite:** Phase 0 done; work on branch `phase-1-fixes`.
**Method for every item:** (1) write a failing test, (2) show it fails, (3) fix, (4) show it passes, (5) run the whole suite, (6) commit.

## Files to give the AI (per item)
Always: `03_QA_FAILURE_ROOT_CAUSES.md` (the relevant section) and `04_SECURITY_AND_RELIABILITY_RISKS.md` (Part 1).
- Routing (0022): `sunday/core/local_parser.py` (the `_match_rule` section around the notes rules, ~lines 540–570), `sunday/core/runtime.py` lines 1698–1757, `tests/test_assistant1.py` (routing tests).
- 0003: `plugins/calendar/skills.py` (the `reschedule_meeting` tool), `plugins/calendar/plugin.json`, `tests/plugins/calendar/test_calendar.py`, `sunday/core/runtime.py` lines 2180–2225 (confirmation prompt text).
- 0080: `plugins/calendar/skills.py` (the ICS functions), calendar tests.
- 0069: `plugins/utilities/skills.py` (thesaurus), utilities tests, `sunday/qa/powers.py` line ~526.
- 0043: `plugins/memory/skills.py` (password manager function around line ~349), memory tests.
- 0023: `plugins/personal_notes/skills.py` (`clean_note`), its test, `sunday/qa/powers.py` lines 180–215.
- Scheduler: `sunday/plugins/scheduler.py`, `tests/test_plugins.py`.

## Tasks

### 1.1 Routing order (0022) — highest value
Reorder so specific plugin rules win and web search is last. Prevent the web-search fallback from capturing phrases that name local data (notes, tasks, calendar, contacts, mail). Move the hard-coded rules from `runtime.local_tool_intent` into the parser module with explicit priority numbers. Add a table-driven routing test with ≥ 25 phrases including the QA ones and near-misses. Verify no existing routing test changes meaning.

### 1.2 Meeting rescheduling (0003)
Resolve titles to events; handle zero/one/many matches; build the confirmation text from resolved data; add the manifest field `confirm_text` (optional) so the runtime does not need a hard-coded `if/elif` chain; keep the old messages as default. Test the full confirm flow with fakes, plus all failure cases listed in doc 03.

### 1.3 ICS importer (0080)
Harden as listed in doc 03. Keep treating the input as untrusted. Add realistic samples (multi-line, folded lines, all-day, UTC, TZID, malformed, injection text).

### 1.4 Thesaurus (0069), password manager (0043), note cleaner (0023)
As in doc 03. Add NEEDS SETUP to the harness status handling and mark 0043 accordingly. For 0023, first run the tool directly with the QA note and inspect its structured result before deciding whether the tool or the harness is wrong.

### 1.5 Remove canned replies from `chat_with_ai`
Delete the four hard-coded answers. If a test depended on one, change the test to use a fake provider. Add a test that proves the provider is called for "what is the capital of India".

### 1.6 Scheduler robustness
Run the job first, then remove it on success; on failure, keep it with an incremented attempt count and a backoff, up to a limit, then mark failed and log. Add a "missed while off" policy (run if late by less than N minutes, otherwise notify once). Tests with an injected clock: success, failure+retry, permanent failure, restart with overdue jobs, cancel during run.

### 1.7 Small hardening items
- Use UTF-8 explicitly for all status/event/history writes; write via temp file + replace.
- Rotate `sunday_events.jsonl` by size.
- Replace `print` with the `logging` module in code you touch; keep the console output format the HUD parses if any (check before changing).
- Make `spoken_confirmation` handling unchanged for now (Phase 2 replaces it) but add a test documenting current behaviour.

### 1.8 Improve error reporting
When a tool fails, the reply should say what failed and what Sunday did **not** do ("I did not reschedule the meeting because…"). Add tests for failure phrasing. Never report success unless the tool returned ok.

### 1.9 Verify confirmation flows end to end
Tests for: request → prompt → voice yes → executes; typed yes → refused with message; no → cancelled; timeout → expired; another command while pending; two risky requests in a row; agent switch while pending.

### 1.10 Regenerate and publish status
Re-run the QA harness on Windows. Update `docs/POWERS_STATUS.md`. Expect the six items to become: 0003/0022/0080/0069 WORKING, 0043 NEEDS SETUP, 0023 WORKING or explained.

## Acceptance criteria
- All new tests pass; all 125 original tests still pass.
- The six QA items are resolved as described, with a short written explanation each in `docs/WORK_LOG.md`.
- No behaviour regression in the manual checklist.

## Report back format (ask the AI to produce this at the end)
Files changed · why · what was implemented · tests added · tests run with real output · remaining limitations.

## Pitfalls
- Do not "fix" 0003 by changing the QA phrase to use an event ID — the user will say titles.
- Do not widen the regex until it matches everything; add the data-source guard instead.
- Do not delete the old tests; correct them with an explanation.
