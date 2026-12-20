# PHASE 0 — BASELINE AND SAFETY (plus optional Phase 0.5)

**Goal:** be able to break things safely and know exactly what "working today" means.
**Time:** 1–2 evenings. **Best done by you**, with the AI only explaining errors.

## Files to give the AI
`00_START_HERE.md`, `13_TESTING_STRATEGY.md`, `README.md`, `requirements.txt`, `.env.example`, `.gitignore`, `Start_Sunday.bat`, and only the error text if something fails.

## Tasks

### 0.1 Backup (before anything else)
1. Close Sunday completely (check Task Manager for leftover Python and WebView processes).
2. Copy the whole `D:\ai\JarvisAI` folder to a dated folder such as `D:\ai\JarvisAI_backup_2026-12-19`. Make the copy **read-only** afterwards.
3. Also zip the copy to a second location (external drive or cloud storage you trust). The backup contains personal data (reminders, health reminders, history) — do not upload it to public places.
4. Prove it: open the backup copy once (or just run its tests) to confirm it is complete.

### 0.2 Version control
1. Install Git. In the project folder run `git init`.
2. Before the first commit, check `git status` and make sure nothing secret or personal is listed (no `.env`, no `plugin_data/`, no `credentials*`, no `token*`, no `chat_history.json`, no `sunday_settings.json`). Fix `.gitignore` if anything appears — your file already ignores most of these; double-check `scheduled_jobs.json`, `plugin_activity.json`, `sunday_status.json` (they are listed).
3. Make the first commit: "Baseline before upgrade". Create a branch `phase-0-baseline`.

### 0.3 Record the environment (write `docs/ENVIRONMENT.md`)
Windows version; Python version; CPU, RAM, free disk; GPU and VRAM; microphone and speaker; installed Chrome path; whether KeePassXC, Tesseract, Ollama, Git are installed; which AI provider keys you have (**names only, never values**); which model IDs actually exist on your accounts (run `providers.py` as the README describes). These facts drive Phase 4 decisions.

### 0.4 Reproducible environment
1. Rebuild a **fresh** virtual environment from `requirements.txt` (delete the old `.venv` only after the backup exists).
2. If PyAudio fails to install, note the Python version and try a supported one (the batch file expects 3.10–3.12).
3. When the app and tests work, record exact installed versions (`pip freeze`) in `requirements.lock.txt` and keep `requirements.txt` readable with sensible lower bounds. Split heavy optional packages later into `requirements-optional.txt`.
4. Install dev tools: pytest, ruff, pip-audit and a secret scanner.

### 0.5 Run the existing tests
1. Run the full test suite on Windows. In my Linux sandbox, with the speech libraries installed, **125 passed**. Record your result. If you see differences, those are Windows- or environment-specific findings — write each one in `docs/KNOWN_ISSUES.md`.
2. Run the QA harness (`sunday/qa/powers.py`, as described in `docs/POWERS_STATUS.md`) and save the output. Compare with the report: 93 working / 6 broken / 1 hardware.

### 0.6 Verify startup and shutdown (manual checklist)
- `Start_Sunday.bat` opens the HUD; the startup self-test shows mic, wake model, STT, TTS.
- Say "Hey Jarvis" and a harmless command; typed input also works.
- Close via the HUD; confirm no Python or WebView2 processes remain.
- Disconnect the internet and note what stops working (STT and chat, as expected).
- Kill the assistant process forcibly while idle and check that the HUD shows the offline state and that restart is clean.

### 0.7 Configuration and secret handling checks
- Confirm `.env` exists only locally and is ignored by Git.
- Confirm no key appears in logs: run a session with logging on, then search the log text for the first and last 4 characters of each key (do this yourself, locally).
- Run the secret scanner on the repo and the history.
- Run `pip-audit`; record findings; do not "fix" by upgrading blindly — note them for later.

### 0.8 Tidy-up on a branch (optional, safe)
Move (do not delete) `bat_err.txt`, `bat_out.txt`, `gui_err.log`, `PHASE2_PROMPT.md` into `archive/`. Leave `legacy/` where it is for now. Commit.

### 0.9 Optional Phase 0.5 — make logic testable without audio
Problem: `sunday/core/runtime.py` imports `speech_recognition` and `pyttsx3` at the top, and ~100 module-level variables hold state. Plan (small steps, each with tests green):
1. Move the heavy imports inside the functions that use them (lazy imports) so importing the module is cheap and does not need audio libraries.
2. Introduce an `AssistantState` holder (see doc 05) and move **one group** of globals at a time (first the confirmation/agent state, then voice state). Keep old names working as thin aliases until all callers are updated.
3. Do not change behaviour. Pure refactor. The 125 tests are the guard.
Stop here if time is short; Phase 1 does not require this, but Phase 2 will be easier after it.

## Useful line ranges in `runtime.py` (so you can hand the AI small slices)
- Globals and settings: 41–175
- Chat history, mode and GUI notify: 185–325
- GUI control commands: 340–521
- TTS: 525–852
- Speech recognition and wake word: 855–1194
- Prompt building and chat: 1197–1630
- Tool intent (local + model): 1698–1876
- Agent switching and system commands/dispatch: 1879–2234
- Per-turn processing: 2237–2333
- Self-test and `main`: 2363–2658

## Acceptance criteria
- A backup exists and was verified; Git is initialised with a clean first commit.
- `docs/ENVIRONMENT.md`, `docs/KNOWN_ISSUES.md` exist.
- Tests and QA harness results are saved and compared with this pack's numbers.
- Startup/shutdown checklist ticked.
- No secrets in the repo; scan result recorded.

## Pitfalls
- Don't "fix" failing tests yet; just record them.
- Don't upgrade packages during the baseline.
- Don't delete the old `.venv` until the new one works.
