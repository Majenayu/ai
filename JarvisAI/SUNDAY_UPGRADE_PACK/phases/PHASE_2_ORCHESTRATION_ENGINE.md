# PHASE 2 — REAL AGENT ORCHESTRATION

**Goal:** Sunday plans multi-step tasks, executes them one step at a time through the existing registry, inspects every result, recovers within limits, asks permission through code-enforced gates, and reports exactly what happened.
**Prerequisites:** Phases 0 and 1. Phase 0.5 strongly recommended.
**Branch:** `phase-2-engine`. This is the hardest phase — split it into the milestones below and do not start M3 before M1–M2 are green.
**Best model:** use your strongest free model/credits here and review every diff.

## Files to give the AI
`01_PROJECT_AUDIT.md` (§2, §4.2, §4.3), `05_TARGET_ARCHITECTURE.md`, `06_PERMISSIONS_AND_SAFETY_MODEL.md`, `13_TESTING_STRATEGY.md` (engine and injection sections), `sunday/plugins/registry.py`, `sunday/plugins/base.py`, `sunday/plugins/loader.py` (only `_register_tools`), `sunday/ai/providers.py`, and `sunday/core/runtime.py` lines 1698–1876 and 2180–2233 (as references, not for editing in M1–M2).

## Design decisions already made (do not re-debate)
- Single process; SQLite for task state; no new servers.
- The model **proposes**, code **disposes**: every plan and step is validated by code.
- Fast path stays; the engine handles multi-step or ambiguous goals.
- Plans are short (≤ 8 steps by default) and expressed as strict JSON with a fixed schema.

## Milestone M1 — Structured results and approvals (security foundation)
1. **Structured results:** make `registry.execute()` the primary path; define a result record: ok, speech text, display text, data, what changed, error code, duration. Keep `run()` returning speech for old callers. Tests prove old behaviour is unchanged.
2. **Verify hook (optional per tool):** a tool may declare a verification function or rule (file exists, row count changed). The engine reports success only if the hook passes. Add hooks to a few existing tools first (reminders, calendar create, notes) as examples.
3. **Approval manager** (`sunday/security/approvals.py`): create / list / approve / deny / expire; token bound to tool + argument hash + expiry; single use; channels voice and HUD; queue support. Replace the boolean `spoken_confirmation` internally while keeping a compatibility shim that the current voice flow uses (the shim creates and immediately consumes an approval so behaviour is unchanged).
4. **Central permission checks** in the registry: the tool's declared permissions must be a subset of the plugin's granted permissions, **and** of the active agent's scope (when an agent scope is supplied). Add the manifest `confirm_text` field (optional) used to build the approval summary.
5. **Audit log** (`sunday/security/audit.py`): append-only, redacted, rotated.
6. **HUD:** show pending approvals with Approve/Deny; send results back through the existing command-file channel. A HUD click must create a valid approval **only for the exact displayed approval id**.
Tests: see doc 13 (registry and approvals).

## Milestone M2 — Task store and executor skeleton (no model yet)
1. **Task store:** SQLite tables for tasks, plan steps, step attempts, results, approvals, events. Checkpoint after every step. Provide read APIs used by the HUD and the final report.
2. **Executor:** takes a validated plan and runs steps in order through the registry; supports result references between steps (a step's argument may point to an earlier step's output field; the executor resolves it from stored results, never from model text); enforces limits (max steps, tool calls, retries per step, per-step timeout, per-task wall clock, max stored output size per step); honours a cancellation token; asks the approval manager for confirm/dangerous steps and waits with a timeout.
3. **State machine:** as in doc 05 §4. Illegal transitions raise errors and are tested.
4. **Retry policy:** retry only on errors marked retryable (timeouts, transient network); never retry a step whose side effect may have happened unless the tool declares itself idempotent or the verify hook shows it did not happen.
5. **Report generator:** builds the final report from step records — completed / skipped / failed (with reason) / remaining / what changed / what needs the user.
6. **Resume on restart:** tasks left `running` at start-up are marked `interrupted`, reported, and (if safe) resumable by the user's request.
Tests: scripted plans with **fake tools** (clearly named fakes) covering success, failure, retry, timeout, cancel, approval granted/denied/expired, limits exceeded, crash recovery, and the no-false-success test.

## Milestone M3 — Planner (model in the loop)
1. **Planner prompt builder:** inputs are the user goal, a *shortlist* of relevant tools (not all 122; choose by keywords/ownership/embedding or ask a small model for a shortlist), the current working memory (recent entities), safety limits, and the schema. Observations from earlier steps are included as clearly marked untrusted data, truncated to a budget.
2. **Output contract:** JSON with fields for goal restatement, steps (id, tool or agent, arguments, depends_on, expected outcome, why), questions for the user if information is missing, and an `is_complete` flag in replans.
3. **Validator** (code): unknown tool → reject; schema-invalid arguments → reject; tool not allowed for the agent → reject; too many steps → reject; step after untrusted content that adds a new tool category → needs approval or reject; circular dependencies → reject. One **repair attempt** by sending the validator's errors back to the model; second failure → tell the user plainly and fall back to asking a question or doing nothing.
4. **Clarification:** if required information is missing (which file? which date?), the engine pauses in `awaiting_input` and asks. The answer resumes the same task.
5. **Replanning:** triggered by a failed step, an unexpected result (empty search, ambiguous match), or user feedback. Limited count (default 2 per task). The replanner sees the done steps and their results, and may only change **remaining** steps.
6. **Model roles:** use the provider router with a "planner" role and model preferences configurable separately from chat/classifier.
7. **Testing the planner without a real model:** a `FakeModel` that returns scripted JSON (valid, invalid, malicious) for tests. Then separately run a **planner evaluation set** of ~20 real goals against each real model you intend to use and record pass rates in `docs/MODEL_EVALUATION.md` (valid JSON %, correct tools %, complete tasks %).

## Milestone M4 — Integration into the conversation
1. **Router:** decide fast vs slow path with explicit signals first (see doc 05 §3). Tests with phrases.
2. **Progress reporting:** engine events go to the HUD (plan list with step states) and, for voice, short spoken updates: acknowledgement at start, one update per major step if the step takes longer than a few seconds, a final report. Spoken updates must be interruptible and optional ("quiet mode").
3. **Cancellation:** "stop", "cancel that", HUD button. Cancels running step (tools running subprocesses must be killable), stops speech, reports what was and wasn't done.
4. **References:** "continue what you were doing" resumes the most recent `interrupted`/`blocked` task; "that file" uses working memory. Ask when ambiguous.
5. **Kill switch integration:** kill switch cancels all tasks and clears approvals.
6. **Time budgets:** planned tasks are exempt from the 12-second chat budget but each model call keeps its own timeout.

## Milestone M5 — Demonstration workflows (using only tools that already exist)
Before Phase 5 adds file tools, prove the engine on workflows composed of existing plugins, for example:
- "Check my calendar tomorrow, find a free 30-minute slot, add 'Review report' there and remind me 10 minutes before."
- "Make a checklist for Saturday's trip from my notes and set reminders for each item."
- "Summarise my unread mail and create tasks for anything that needs a reply."
Each should complete with a verified report; each should have a failure variant tested (e.g. no free slot → replan or ask).

## Acceptance criteria
- Approval tokens enforce exact-argument binding; all registry/approval tests pass.
- Engine scenario suite and prompt-injection suite pass.
- Limits are enforced in code (tests prove each limit stops the task).
- Cancel works mid-task; state survives restart.
- The three M5 workflows complete on your PC, and their reports match the audit log.
- All earlier tests still pass.

## Pitfalls
- Don't let the model output Python or shell; only JSON steps for registered tools.
- Don't pass the whole tool catalogue to the model; shortlist.
- Don't feed raw documents into the planner without truncation and labelling.
- Don't have the engine speak success before the verify hook runs.
- Don't implement "agents" as extra model calls with new personas yet — Phase 6.
