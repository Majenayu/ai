# PHASE 7 — TESTING AND POLISH

**Goal:** prove the system works end to end, recovers from failure, respects privacy, performs acceptably, and is honestly documented.
**Branch:** `phase-7-polish`.

## Files to give the AI
`13_TESTING_STRATEGY.md`, `14_PROGRESS_TRACKER.md`, `docs/WORK_LOG.md`, `docs/KNOWN_ISSUES.md`, `docs/PERFORMANCE_BASELINE.md`, `docs/MODEL_EVALUATION.md`, `README.md`.

## Tasks

### 7.1 End-to-end workflows (run on Windows, record outcomes)
Create 12 scripted scenarios that mix voice or typed input, memory, tools and agents, for example:
1. Brief-style request: "What's on today, and remind me to prepare for the 3pm."
2. Research → note → reminder.
3. The "report → summary → presentation → project folder" workflow.
4. Code task: read failing test output, propose a patch, apply after approval, re-run tests (on a fixture project).
5. Memory: tell Sunday a preference; next day, use it; correct it; delete it.
6. Ambiguity: "open that file" with two candidates.
7. Interrupted task: close Sunday mid-task, restart, resume or report.
8. Offline day: no internet, local models.
9. Approval denied midway.
10. Prompt-injection document and email.
11. Provider rate-limited; fallback to local model.
12. Mic muted/unavailable; typed use only.
Each scenario has a written expected report and is repeated three times to catch flakiness.

### 7.2 Failure and recovery tests
Kill the process at random steps (engine and scheduler); corrupt a settings file; fill the disk quota in a temp drive; revoke a folder permission; return garbage from the provider; slow tool beyond timeout; HUD crash while a task runs (task must continue or pause safely).

### 7.3 Privacy tests
Local-only mode network test; memory deletion verification; log redaction scan; export contains only what it should; no audio on disk after sessions; profile separation.

### 7.4 Performance
Repeat the Phase 4 baseline plus: engine overhead per step, memory retrieval latency, CPU/RAM while idle, start-up time, size of logs after a day. Compare with targets in doc 09 §5.

### 7.5 UI behaviour
Check the HUD at 1366×768 and 1920×1080 (the sizes in `ui/screenshots/`): plan panel readable, approvals clear, no text overflow, reduced-motion setting respected, keyboard accessibility for approve/deny and cancel. Refresh the screenshots from the real app.

### 7.6 Documentation
Update `README.md` to match reality: Ollama, local STT, scope config, approvals, memory controls, limits. Write `docs/ARCHITECTURE.md` (condensed doc 05, with real module names), `docs/SECURITY.md` (doc 06 as implemented), `docs/OPERATIONS.md` (backups, restore, upgrade, troubleshooting), `docs/LIMITATIONS.md` (honest list). Remove the `legacy/` folder only now, and only into `archive/` after a final backup.

### 7.7 Release routine
Tag a version; full test run; QA harness run; backup; changelog with files changed and test results.

## Acceptance criteria
- All default tests green; Windows manual checklist fully ticked.
- The 12 scenarios pass 3 of 3 runs, or failures are documented in `docs/LIMITATIONS.md`.
- Claims in README are only those permitted by doc 13 §6.

## What to keep doing after Phase 7
Use Sunday daily for two weeks; keep a log of every wrong answer or failed task; turn each into a test; fix; repeat. That loop is how an assistant becomes reliable.
