# Prompt — Phase 2 (Orchestration engine)

Today's milestone: **Phase 2, milestone M__** (one milestone per chat: M1 results and approvals, M2 task store and executor, M3 planner, M4 integration, M5 demo workflows).

Attached: `phases/PHASE_2_ORCHESTRATION_ENGINE.md`, `05_TARGET_ARCHITECTURE.md`, `06_PERMISSIONS_AND_SAFETY_MODEL.md`, `13_TESTING_STRATEGY.md`, and the source files listed for this milestone.

Please:
1. Start with a short design for this milestone only: new files, changed files, public interfaces (names and fields, described in words), and the tests you will write. Wait for my OK.
2. Build tests first, with **fake** tools and a **fake** model clearly named as fakes.
3. Enforce all limits and approvals in code. If a rule exists only in a prompt, treat that as a bug.
4. Treat every tool result as untrusted data; include the injection tests.
5. Never report a task as complete unless the verification step passed.
6. At the end, tell me what is still not covered by tests.
This is security-sensitive: after you finish, do a self-review answering: what can go wrong; which paths bypass the approval manager; what happens on crash, cancel and timeout.
