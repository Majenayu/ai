# Work Log

## 2026-12-21 — Upgrade pack completion pass (Coder)

Audit first: the tracker understated reality. Phase 2 was done, and 0003
(title->event resolution + tests), 0022, 0080 and canned-reply removal were
already in code. Remaining Phase 1 items were fixed in this pass:

- 0023 clean_note: filler removal no longer deletes meaningful words
  ("like", "actually") inside sentences; speech reads the cleaned points
  when there are three or fewer. Harness already checks speech+display.
- 0043 open_password_manager: checks known install paths + PATH, says
  "KeePassXC is not installed" with `needs_setup` data, allowlist extendable
  via `SUNDAY_PASSWORD_MANAGERS` JSON env. Harness classifies it NEEDS SETUP.
- 0069 thesaurus: deduped synonyms, definition-level synonyms included,
  source labelled (online dictionary vs offline fallback), clearer offline
  message. Harness accepts brief/succinct/terse/short. Tests mock the API.
- Scheduler: jobs are removed only after success; failures retry with
  exponential backoff up to max_attempts then mark failed; jobs missed while
  off (overdue beyond grace) are marked missed and notified once, not run.
- UTF-8: mode/chat-history/status writes are explicit UTF-8, atomic via
  temp+replace; `sunday_events.jsonl` rotates at SUNDAY_EVENT_MAX_BYTES
  (default 5 MB) to `.1`.
- Phase 0.5: runtime imports without speech_recognition/pyttsx3 installed
  (lazy/optional audio imports); voice functions still fail clearly if absent.
- Phase 0: docs/ENVIRONMENT.md recorded, .gitignore hardened (personal DBs,
  .env.*, mode/status/event files, stray test outputs), requirements-dev.txt
  added. Backup zip exists at D:\ai\JarvisAI.zip (2026-12-19) — Majen to
  verify it opens; git/venv/pip-audit/startup checks need his terminal.
- Phase 6 schema: agent.json now supports optional tool_allowlist, scope
  permissions, and limits, validated in sunday/agents with an enforcement
  helper. Per-agent values still to be assigned/confirmed.

Tests added: tests/test_phase1_reliability.py (scheduler success/retry/
missed, clean_note, password NEEDS SETUP, thesaurus mocked + offline).
Local logic tests passed in Muse's sandbox; full suite must be run on the PC:
`python -m pytest tests -q`.

## 2026-12-21 (later) — Phases 3-7 modules + Windows test result

Majen ran the suite on Windows: **285 passed**, 1 warning (Python 3.10
FutureWarning from google api_core), 42 subtests passed. Note: in PowerShell
use `Set-Location D:\ai\JarvisAI` (or `cd D:\ai\JarvisAI`); `cd /d` is cmd.exe.

New tested packages copied to the PC (61 new tests, stdlib-only):
- `sunday/memory_service/` Phase 3, `sunday/computer_use/` Phase 5,
  `sunday/voice_pipeline/` Phase 4, `sunday/agents_ext/` Phase 6.
- Tests: `tests/test_upgrade_*.py`; mapping in `docs/UPGRADE_IMPLEMENTATION.md`.
- Tracker updated: code-complete items ticked; live-PC verification items
  left unticked and marked "(verify on PC)".

Next run on PC should be 285 + 61 = 346 passed:
`python -m pytest tests -q`

Majen re-ran on Windows after the CRLF fix: **346 passed**, 1 warning, 42 subtests. Code side of the upgrade pack is verified on Windows.
