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

## 2026-12-21 (live wiring)
- New live plugins: `plugins/unified_memory` (remember/search/list/forget/
  proposals/confirm/pause/summary, HUD list panel, agent chrono) and
  `plugins/computer` (scoped list/search/read/create/edit, web fetch, git
  status, upgrade_status with voice/agents HUD data, agent forge).
  Write tools are risk=confirm so registry approval gates them; computer
  roots via SUNDAY_COMPUTER_ROOTS, default Documents+Desktop.
- Runtime: `_unified_memory_context()` injects capped relevant memories
  into the chat system prompt (fail-safe, respects pause).
- Tests: tests/test_live_plugins.py (manifests+panels, memory flow,
  scoped files incl. .env denial, upgrade status). Expect 349 passed.

## 2026-12-21 (approvals/security hardening)
- Approvals audit: bare spoken_confirmation=True no longer self-approves;
  it only settles a staged approval for the exact tool+arguments.
  Dangerous tools reject voice approval (HUD required) in ApprovalManager
  approve/consume, registry, and shim. enforce_confirmations=False and
  build_registry no longer bypass approvals; executor always awaits
  approval for confirm/dangerous; runtime refuses unstaged approvals.
- Computer security: scope rejects UNC, drive-relative/other-drive, ADS,
  trailing dots/spaces, reserved names, 8.3 names; broader credential
  denial (browser DBs, .git-credentials, auth.json, etc., case-insensitive).
  Web fetch rejects localhost/metadata/numeric-encoded IPs and validates
  redirects before following. Fixed computer plugin GitTool scope argument.
- Memory: more sensitive patterns (Bearer, JWT, xox/AIza/glpat, CVV);
  context markers neutralised; runtime wraps memories as [MEMORY DATA].
- KeePassXC: NEEDS SETUP. Install: download KeePassXC from
  https://keepassxc.org/download/ (Windows installer), install, launch it
  once and create/open your .kdbx database, then ask Sunday to open the
  password manager. Sunday only launches it; it never reads passwords.
- New tests: test_registry_approvals, test_approvals_edge,
  test_computer_security, test_memory_security, test_startup_smoke.
- Honest gaps: full suite must be re-run on Windows 3x by Majen (terminal
  blocked for Muse); mic/HUD live checks, backup-zip verify, pip-audit,
  QA harness regeneration still pending; voice STT unmeasured; Ollama not
  installed; screenshot/OCR/PDF optional deps unverified.

- pip-audit baseline 2026-12-21: 95 findings in 3 packages — filelock 4.1.0 (fix 4.3.0), pillow 12.3.0 (fix 13.0.0), setuptools 65.5.0 (fix 84.1.0). Upgrade prompt saved as docs/PIP_AUDIT_PROMPT.md; upgrades not yet run (terminal blocked for Muse).

- 2026-12-21 approvals follow-up: Windows baseline 380 passed/7 failed exposed old bare-yes/dangerous-voice tests + legacy inner-registry double-gate; fixed (dangerous=HUD only, nested authorized-call context). setuptools 65.5.0→84.2.1, pip check clean, full suite 388 passed, 1 skipped. Pillow 13/filelock 4.3 require Python 3.11+; venv is 3.10, so remaining pip-audit findings need Python 3.12 venv move.

- 2026-12-21 Python 3.12 venv (.venv312, 3.12.7): pillow 13.0.0, filelock 4.7.0, setuptools 84.2.1; pip-audit: No known vulnerabilities (95→0). Suite initially 29 failed (sqlite connections never closed, WinError 32 on temp cleanup), then 18 (close without commit); fixed _db_connect in calendar/habits/health_reminders/memory/personal_notes/reminders/tasks to commit+close. Final: 388 passed, 1 skipped on 3.12. requirements.txt pins pillow>=13.0.0 (needs Python 3.11+). Old .venv (3.10) kept as fallback with 86 audit findings.

- 2026-12-21 flake fix: engine service wait_idle tracked only executor thread; now tracks planning/answer/resume workers, speaks final report before unregistering, prunes dead threads, start() waits up to 2s for task id. Engine tests 43 passed x3, full suite 388 passed/1 skipped on .venv312. pip-audit task complete: 95 findings -> 0 in .venv312.

- 2026-12-21 startup/backup/pre-commit: Start_Sunday.bat switched to .venv312 (only launch script; .venv fallback untouched), import check PIL 13.0.0, suite 388 passed/1 skipped. Backup D:\ai\JarvisAI.zip verified: 965 MB, 19298 entries, testzip None, top-level JarvisAI/. Pre-commit: git root D:\ai, 27 modified + 15 untracked after .gitignore fix (added .venv312/, *.sqlite*, *.kdbx, pre_upgrade_freeze.txt, git_status.txt, git_tracked.txt); secret-pattern grep clean; no suspicious tracked files. NO commit made. Pending-user: manual HUD approval/voice session, KeePassXC install + QA harness.

## 2026-12-21 night — Cybersecurity category 0501-0600 (Aegis)
Majen authorized while sleeping. New plugins/cybersecurity: 37 tools,
list_ids exactly 501-600 (63 real checks/actions, 37 structured guides,
needs-setup where key/dependency/hardware required). Defensive only;
CyberSentinel offensive sunday.ts NOT ported. Confirm: defender_scan,
file_encryption_helper, privacy_cleanup, access_control, screen_privacy.
Dangerous (HUD): secure_delete, firewall_adjust. Tests:
tests/test_cybersecurity.py (12 tests, sandbox stub green x3).
Coverage: docs/CYBERSECURITY.md. NOT committed/pushed; Majen to run
pytest on .venv312 and HUD hand-test. Voice lock/PIN = needs-setup only.
