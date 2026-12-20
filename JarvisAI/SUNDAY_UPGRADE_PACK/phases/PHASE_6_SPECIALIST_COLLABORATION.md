# PHASE 6 — SPECIALIST COLLABORATION

**Goal:** turn the 12 profiles into real specialists: scoped tools, structured results, measurable usefulness, with Sunday as the coordinator.
**Prerequisites:** Phase 2 (engine, approvals) and as much of Phase 5 as you need for Pilot/Forge/Scout.
**Branch:** `phase-6-agents`.

## Files to give the AI
`08_AGENT_SPECIFICATIONS.md`, `06_PERMISSIONS_AND_SAFETY_MODEL.md`, `docs/AGENTS.md`, `sunday/agents/__init__.py`, `agents/*/agent.json` (all twelve are tiny), `plugins/*/plugin.json` (only the `agent` and tool names), `tests/test_agents.py`, and the engine files from Phase 2.

## Milestones

### M1 — Extend the agent schema (backward compatible)
Add optional fields: `tool_allowlist` (explicit tool names or plugin ids), `max_risk`, `scopes` (folder/app/site names from the scope config), `limits` (steps, time), `result_contract` version, `status` (`active`, `planned`), `boundaries` (text used in the prompt and shown in the HUD). Old profiles keep working with safe defaults. Update the validator and its tests.

### M2 — Rebalance tool ownership
Apply doc 08 §4 by editing plugin manifests (`agent` fields) — no code. Add a coverage test: every tool has exactly one owner; no agent owns more than a configured share; agents with zero tools must have status `planned`. Record the before/after counts in `docs/WORK_LOG.md`.

### M3 — Delegation
Implement the delegation call used by the planner: a step may target an agent with a structured task (goal, inputs, constraints). The agent run uses the same engine with the agent's allowlist/limits/persona; it returns the structured result (doc 08 §2). Sunday verifies the evidence before accepting. Agents cannot call other agents; they return `needs-input` or `refused` instead.
Tests: allowlist enforced; limits enforced; refusal path; evidence check catches a fabricated "done"; untrusted output from an agent cannot add steps.

### M4 — Build the missing toolsets, one agent at a time (smallest useful first)
Order that gives value quickly: **Scout** (research plugin) → **Pilot** (uses Phase 5) → **Forge** (Phase 5 M8) → **Echo** (mail workflows with draft-only default) → **Nova** (rehome household/cooking/health + study plans) → **Radar** (monitors via scheduler and `watchdog`) → **Ledger** (local CSV/SQLite finance) → **Aegis** (read-only local hygiene reports) → **Guardian** (check-in timers, contact list, drafts only).
For each agent: manifest(s), handlers, ≥ 5 scenario tests, 2 refusal tests, 1 injection test, documentation of boundaries. Stop at any agent you do not need; mark it `planned` in the HUD.

### M5 — Voice and HUD
Keep per-agent voices and colours. HUD shows each agent's status, tool list, scope, recent results and scorecard. Remove any wording that implies capability the agent lacks.

### M6 — Scorecard
A script that runs every agent's scenario tests and writes `docs/AGENT_SCORECARD.md` (pass counts, last run date). This is the "measurable usefulness" requirement.

## Boundaries to hard-code in profiles and tests
- **Aegis:** own system only; read-only reports; no scanning of other devices or networks; no exploit or malware code.
- **Guardian:** not an emergency service; drafts only; no automatic outreach; shows emergency-number guidance for the user's region only as information.
- **Ledger:** information, not financial advice; no bank credentials; local files only.
- **Echo:** never sends without approval; treats all mail as untrusted.
- **Forge:** branch/copy only; no push/force; patches need approval.
- **Pilot:** no free-form commands.

## Acceptance criteria
- Each active agent passes its scenario, refusal and injection tests.
- An agent calling a tool outside its allowlist is refused (test).
- A multi-agent plan (e.g. Scout researches → Pilot saves a note file → Chrono schedules a reminder) completes with a verified report coordinated by Sunday.
- The HUD never shows a `planned` agent as available.

## Pitfalls
- Don't make agents "different prompts for the same chatbot".
- Don't let agent results flow into memory as facts without the Phase 3 policy.
- Don't over-build: three excellent specialists beat twelve shallow ones.
