# Known Issues

## Phase 1

### ICS importer (0080)
Fixed in 377de44: continuation lines are unfolded, `DTSTART;VALUE=DATE` and
`DTSTART;TZID=...` parse. `TZID` is dropped and the time is kept as local
time (10:00 America/New_York is stored as 10:00); there is no time-zone
conversion yet.

### Phase 1.6 — Scheduler robustness
Not started.

## Phase 2 — Orchestration engine (M1–M5 done in code)

Verified by automated tests only (279 tests, `python -m pytest tests`):
approvals, permission/scope checks, audit log, task store, executor limits,
retries, cancel, crash recovery, planner validation and repair, replanning,
untrusted-content rules, router phrases, HUD bridge commands, and the three
M5 workflows on the real plugins with a scripted planner (Gmail mocked).

Not yet verified on the PC (needs you, a microphone and the HUD window):
- The three M5 workflows spoken end to end with a real planning model.
- Saying "yes" / "no" to a task step, and the HUD Approve/Deny and
  Cancel task buttons (the HUD layout was not checked at 1366×768).
- "stop" / "cancel that" during a running task, and "continue what you
  were doing" after restarting Sunday.

Limitations:
- A tool that hangs past its step timeout cannot be killed (Python threads
  cannot be stopped). The executor stops waiting and marks the step failed;
  the thread finishes in the background and its result is discarded.
- A step interrupted by a crash is never repeated if it writes anything;
  Sunday reports it and asks you to check.
- Planning sends a 4–6k-token prompt. On free tiers (Groq) this hits the
  tokens-per-minute limit after 2–3 plans a minute; see
  docs/MODEL_EVALUATION.md.
- Agent scopes (which permissions each specialist may use) are enforced
  when supplied, but no agent declares one yet. That is Phase 6.
- The voice "yes" for a task step approves only the step most recently
  read aloud; if a single-tool confirmation is also pending, that one is
  answered first.
