# 14 — PROGRESS TRACKER

Tick boxes as you finish. Record date and commit id beside each.

## Phase 0 — Baseline and safety
- [ ] Full backup copy of `D:\ai\JarvisAI` made and opened to confirm it runs
- [ ] Git initialised; first commit made; `.gitignore` reviewed
- [ ] Python version, hardware and microphone recorded in `docs/ENVIRONMENT.md`
- [ ] Virtual environment rebuilt from `requirements.txt`; versions pinned
- [ ] Existing tests run on Windows; results saved (expect 125 pass; record any difference)
- [ ] QA harness run; status report regenerated and compared
- [ ] Startup and shutdown verified (no leftover processes)
- [ ] Secret scan and `pip-audit` run
- [ ] Stray files moved or removed on a branch (`bat_*.txt`, logs)
- [ ] Phase 0.5: runtime imports no longer require audio libraries to run logic tests (optional but recommended)

## Phase 1 — Repair reliability
- [x] 0022 routing order fixed — 377de44
- [ ] 0003 title→event resolution + confirmation text + tests
- [x] 0080 ICS parser hardened + tests incl. injection sample — 377de44
- [ ] 0069 thesaurus test mocked; offline fallback tested
- [ ] 0043 reclassified SETUP; clearer message; allowlist configurable
- [ ] 0023 investigated; fixed in tool or harness
- [x] Canned replies removed from `chat_with_ai` — 377de44
- [ ] Scheduler runs then removes; failure retried; tests
- [ ] UTF-8 on status files; event log rotation
- [ ] Harness gains NEEDS SETUP; report regenerated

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

## Phase 3 — Memory
- [ ] Memory service + schema + FTS
- [ ] Import of old memory and chat history
- [ ] Extraction rules + proposal/confirmation flow
- [ ] Dedupe/contradiction/supersede
- [ ] Retrieval into prompts with token cap
- [ ] Profile isolation, export, delete, pause
- [ ] Backups + restore drill
- [ ] Summaries and recent-entity resolution

## Phase 4 — Voice and local AI
- [ ] Voice extracted into modules; fake-audio tests
- [ ] Local STT engine selected by measurement
- [ ] VAD and follow-up window
- [ ] Interrupt/stop behaviour measured
- [ ] Ollama documented; local model evaluated with planner tests
- [ ] Local-only mode test
- [ ] Performance baseline recorded

## Phase 5 — Computer use
- [ ] Scope configuration file + enforcement
- [ ] Files plugin (list/search/read/create/edit/move/copy) with approvals
- [ ] Document readers/writers (pdf/docx/xlsx/pptx)
- [ ] Screenshot + OCR
- [ ] Browser/web fetch with untrusted-content handling
- [ ] Approved command templates
- [ ] Dev toolset (read-only first; patches and commits with approval)
- [x] Audit log — 377de44 verified against reports

## Phase 6 — Agents
- [ ] Agent schema extended (allowlist, scope, limits)
- [ ] Tool ownership rebalanced; coverage test
- [ ] Delegation + structured results
- [ ] Each agent has a scenario suite; scorecard generated
- [ ] HUD shows planned/no-tools honestly

## Phase 7 — Testing and polish
- [ ] End-to-end workflows (see phase file)
- [ ] Recovery, privacy and performance tests
- [ ] UI behaviour check on 1366×768 and 1920×1080
- [ ] Docs updated; README matches reality
- [ ] Remaining limitations list published
