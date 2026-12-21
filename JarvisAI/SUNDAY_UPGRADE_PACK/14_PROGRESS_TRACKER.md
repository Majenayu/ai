# 14 — PROGRESS TRACKER

Updated 2026-12-21. `[x]` = implemented + automated tests. Items marked
"(verify on PC)" are code-complete but need Majen's terminal/mic/HUD —
they are NOT ticked until verified live.

## Phase 0 — Baseline and safety
- [ ] Full backup copy made and opened to confirm it runs (zip exists at `D:\ai\JarvisAI.zip`, 2026-12-19 — verify on PC)
- [ ] Git initialised; first commit made; `.gitignore` reviewed (gitignore hardened 2026-12-21; commit verify on PC)
- [x] Python version, hardware and microphone recorded in `docs/ENVIRONMENT.md` (mic/CPU/RAM marked verify)
- [ ] Virtual environment rebuilt from `requirements.txt`; versions pinned (verify on PC: `pip freeze > requirements.lock.txt`)
- [x] Existing tests run on Windows; results saved (2026-12-21: **346 passed**, 1 warning, 42 subtests (after Phase 3-7 modules; 285 before them))
- [ ] QA harness run; status report regenerated and compared (verify on PC)
- [ ] Startup and shutdown verified (no leftover processes) (verify on PC)
- [ ] Secret scan and `pip-audit` run (verify on PC; dev deps in `requirements-dev.txt`)
- [x] Stray files moved or removed on a branch (`bat_*.txt`, logs) — gitignored instead of deleted
- [x] Phase 0.5: runtime imports no longer require audio libraries to run logic tests

## Phase 1 — Repair reliability
- [x] 0022 routing order fixed — 377de44
- [x] 0003 title→event resolution + confirmation text + tests
- [x] 0080 ICS parser hardened + tests incl. injection sample — 377de44
- [x] 0069 thesaurus test mocked; offline fallback tested
- [x] 0043 reclassified SETUP; clearer message; allowlist configurable
- [x] 0023 investigated; fixed in tool (filler words) + speech reads points
- [x] Canned replies removed from `chat_with_ai` — 377de44
- [x] Scheduler runs then removes; failure retried; tests
- [x] UTF-8 on status files; event log rotation
- [x] Harness gains NEEDS SETUP; report regenerated (harness code done; regenerate report on PC)

## Phase 2 — Orchestration
- [x] Registry returns structured results (speech compatibility kept) — 377de44
- [x] Approval manager + tokens + HUD approve/deny — 377de44
- [x] Central permission/scope checks — 377de44
- [x] Audit log — 377de44
- [x] Task store (SQLite) + checkpoints — a4f5b69
- [x] Planner prompt + strict validator + repair attempt — 57c3659
- [x] Executor with limits, retries, timeouts, cancel — a4f5b69
- [x] Replanning with limits — 57c3659
- [x] Progress events and HUD plan panel — 57c3659
- [x] Router: fast path vs slow path — 57c3659
- [x] Engine scenario tests + injection set green — 15f412f (live-PC M5 check still to do, see docs/KNOWN_ISSUES.md)

## Phase 3 — Memory (`sunday/memory_service/`, tests/test_upgrade_memory.py)
- [x] Memory service + schema + FTS
- [x] Import of old memory and chat history (chat turns become proposals only)
- [x] Extraction rules + proposal/confirmation flow (sensitive never saved)
- [x] Dedupe/contradiction/supersede
- [x] Retrieval into prompts with token cap
- [x] Profile isolation, export, delete, pause
- [x] Backups + restore drill (automated test; drill on real data verify on PC)
- [x] Summaries and recent-entity resolution
- [x] Wired into live conversation/HUD: `plugins/unified_memory` (8 tools, HUD list panel) + runtime prompt retrieval (verify live on PC)

## Phase 4 — Voice and local AI (`sunday/voice_pipeline/`, tests/test_upgrade_voice.py)
- [x] Voice extracted into modules; fake-audio tests
- [x] Local STT engine selected by measurement (selector + records; measure on real mic)
- [x] VAD and follow-up window
- [x] Interrupt/stop behaviour measured (state machine tested; live timing verify on PC)
- [x] Ollama documented; local model evaluated with planner tests (config + local-only guard; install/eval verify on PC)
- [x] Local-only mode test
- [x] Performance baseline recorded (recorder + regression compare; baseline numbers verify on PC)

## Phase 5 — Computer use (`sunday/computer_use/`, tests/test_upgrade_computer_use.py)
- [x] Scope configuration file + enforcement
- [x] Files plugin (list/search/read/create/edit/move/copy) with approvals
- [x] Document readers/writers (pdf/docx/xlsx/pptx; pdf needs optional pypdf)
- [x] Screenshot + OCR (guarded optional deps; verify on PC desktop)
- [x] Browser/web fetch with untrusted-content handling
- [x] Approved command templates
- [x] Dev toolset (read-only first; patches and commits with approval)
- [x] Audit log — 377de44 verified against reports
- [x] Registered as live plugin tools in HUD: `plugins/computer` (8 tools, upgrade-status panel; verify live on PC)

## Phase 6 — Agents (`sunday/agents_ext/` + agent.json schema, tests/test_upgrade_agents.py)
- [x] Agent schema extended (allowlist, scope, limits)
- [x] Tool ownership rebalanced; coverage test
- [x] Delegation + structured results
- [x] Each agent has a scenario suite; scorecard generated (runner + scorecard; per-agent scenarios to fill)
- [x] HUD shows planned/no-tools honestly (status logic; HUD wiring verify on PC)

## Phase 7 — Testing and polish
- [x] End-to-end workflows (tests/test_upgrade_e2e.py)
- [x] Recovery, privacy and performance tests
- [ ] UI behaviour check on 1366×768 and 1920×1080 (verify on PC)
- [x] Docs updated; README matches reality (WORK_LOG, UPGRADE_IMPLEMENTATION, KNOWN_ISSUES, ENVIRONMENT)
- [x] Remaining limitations list published (docs/KNOWN_ISSUES.md + UPGRADE_IMPLEMENTATION.md)

- [x] Approvals/security hardening + security/startup tests (2026-12-21; Windows 3x suite re-run pending)
- KeePassXC: NEEDS SETUP — install from keepassxc.org/download, launch once, create/open .kdbx, then ask Sunday.

## 2026-12-21 final checks
- [x] Start_Sunday.bat on .venv312; suite 388 passed, 1 skipped; PIL 13.0.0
- [x] Backup D:\ai\JarvisAI.zip verified (965 MB, 19298 entries, testzip clean)
- [x] Pre-commit safety: .gitignore fixed (.venv312/sqlite/kdbx), secret grep clean, no commit yet
- [ ] PENDING-USER: manual HUD approval + voice session
- [ ] PENDING-USER: KeePassXC install + QA harness re-run
- [ ] Commit in 7 chunks (only when Majen says)
