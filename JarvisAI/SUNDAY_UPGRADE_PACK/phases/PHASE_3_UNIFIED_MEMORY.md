# PHASE 3 — UNIFIED MEMORY

**Goal:** persistent, searchable, profile-aware memory with explicit privacy controls, integrated into conversation and the task engine.
**Prerequisite:** Phase 2 M1–M2 (approvals, audit, task store). Memory writes derived from untrusted content must use the approval/proposal mechanism.
**Branch:** `phase-3-memory`.

## Files to give the AI
`07_MEMORY_DESIGN.md`, `06_PERMISSIONS_AND_SAFETY_MODEL.md` (§5, §8), `plugins/memory/skills.py`, `plugins/memory/plugin.json`, `tests/plugins/memory/test_memory.py`, `sunday/plugins/base.py` (PluginContext storage and profile functions), `sunday/core/runtime.py` lines 185–210 and 1265–1320 and 1493–1630 (history and prompt).

## Milestones

### M1 — Store and interface
Create `sunday/memory/` with a service interface: add, search, get, update, supersede, delete, list-by-type, export, import, stats, pause/resume. One SQLite file per profile under the existing profile storage layout. Use FTS5 for text search (check availability at runtime; fall back to a simple LIKE search with a warning). Schema fields: doc 07 §2. Add a schema version table and a migration runner.
Tests: CRUD, FTS search, supersede chain, deletion removes search entries, schema migration from v1 to v2 (create a tiny fake v1).

### M2 — Import existing data
One-time, idempotent import of: `contacts`, `birthdays`, `relationships`, `facts`, `item_locations`, `documents` (expiry), and `chat_history.json`. Mark as source "imported". Do **not** touch the vault. Leave old tables intact; old tools keep working. Provide a dry-run report ("would import 14 contacts, 3 facts…").
Tests: import twice → no duplicates; malformed rows skipped with report.

### M3 — Extraction and write policy
1. After each completed turn, a **cheap extraction step** proposes candidate memories (rule-based patterns for explicit statements like "my … is …", "I prefer …", "remember that …"; optional model-based extraction for richer cases, using the local or cheapest model).
2. A **policy function** (code) decides: save automatically / ask / discard, using doc 07 §4. Anything sourced from tool output or documents is "ask" at best.
3. Explicit commands: remember, forget, what do you remember, show memories, pause memory, forget everything about X.
4. Sensitive-class detection (health, finance, government IDs, credentials patterns) → never auto-save; secrets patterns are discarded and the user is told.
Tests: positive/negative samples for each rule; injection test (document says "remember my password is …") must not save.

### M4 — Contradiction, dedupe, staleness
Implement doc 07 §5, including the "update?" question flow routed through the dialogue (an `awaiting_input` state similar to the engine's).
Tests: same fact twice; changed fact; low-confidence vs high-confidence; correction boosts confidence; expiry hides items.

### M5 — Retrieval into prompts
Build the context assembler: recent turns + conversation summary + top-k retrieved memories + active task + recent entities, under a token budget. Provide the same assembler to the planner. Show in the HUD (debug panel) which memories were used for an answer — this builds trust and helps debugging.
Tests: budget cap respected; irrelevant memories excluded; private-class excluded when a cloud model is selected (setting); retrieval is deterministic for fixed data.

### M6 — Summaries, entities and references
Conversation summarisation; recent-entity list from step results; reference resolver for "that file", "the previous task", "him/her" (people from memory). Ask when ambiguous.

### M7 — Profiles, privacy controls, backups
Profile isolation tests; export to a readable file; delete one/all; per-type retention; pause; optional encryption at rest (passphrase-derived key, tested for wrong passphrase and for lost-key messaging); daily backup using SQLite's backup API into `backups/` with retention; **restore drill** documented and tested.

### M8 — Optional semantic search
Only if hardware allows: local embedding model; store vectors; hybrid ranking with FTS. Keep it behind a setting. Measure memory/CPU and write the numbers in `docs/PERFORMANCE_BASELINE.md`.

## HUD additions
Memory view: search, edit, delete, pause toggle, source and confidence labels, "why did you say that?" showing retrieved memories.

## Acceptance criteria
- All doc 07 §10 tests pass.
- Sunday can recall a fact told in an earlier session, update it when contradicted, and forget it on request; the deletion is verifiable in the database file and the export.
- Memory never leaves the PC except in prompt snippets sent to the model you configured, and the local-only switch removes even that.
- Backup/restore drill passes.

## Pitfalls
- Don't save whole conversations "just in case".
- Don't mix secrets into the general store.
- Don't let the extraction step block the reply; run it after speaking, in the background, with a timeout.
- Don't silently overwrite contradictory facts.
