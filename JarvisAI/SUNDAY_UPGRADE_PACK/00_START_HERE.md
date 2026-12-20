# SUNDAY UPGRADE PACK — START HERE

Prepared from a direct reading of your uploaded project (`_R2OXBUO.zip`, 111 Python files, 18 plugins, 122 tools, 12 agent profiles) on 19 Dec 2026.

This pack contains **documentation only — no code**. It is written so that you can hand it, a few files at a time, to a free AI assistant or free AI-enabled IDE and have that AI do the coding safely, in small verified steps.

## What is in this pack

| File | What it is | Use it when |
|---|---|---|
| `00_START_HERE.md` | This guide | First |
| `01_PROJECT_AUDIT.md` | Architecture map, flows, what genuinely works, what is weak | Give to the AI first, for orientation |
| `02_CAPABILITY_MATRIX.md` | Feature-by-feature status table | Planning and prioritising |
| `03_QA_FAILURE_ROOT_CAUSES.md` | The six known failures, with the real root cause of each | Phase 1 |
| `04_SECURITY_AND_RELIABILITY_RISKS.md` | Ranked risks with fix direction | Phases 1, 2, 5 |
| `05_TARGET_ARCHITECTURE.md` | The upgraded design and how existing modules fit in | Before any new module |
| `06_PERMISSIONS_AND_SAFETY_MODEL.md` | The approval/permission model to enforce in code | Phases 2 and 5 |
| `07_MEMORY_DESIGN.md` | Unified memory design | Phase 3 |
| `08_AGENT_SPECIFICATIONS.md` | What each specialist must actually do | Phase 6 |
| `09_VOICE_AND_LOCAL_AI_PLAN.md` | Voice improvements, local STT/LLM options, resource needs | Phase 4 |
| `10_DEPENDENCIES_COSTS_AND_PRIVACY.md` | Every proposed dependency: local/free/limits/account/cost | Before adding anything |
| `11_FREE_IDE_AND_AI_TOOLING_GUIDE.md` | Free IDEs and AI helpers, and how to set them up | Now |
| `12_WORKING_WITH_A_FREE_AI.md` | How to work around small context and message limits | Now |
| `13_TESTING_STRATEGY.md` | What to test, how, and the definition of "done" | Every phase |
| `14_PROGRESS_TRACKER.md` | Checklist to tick off | Throughout |
| `phases/PHASE_0` … `PHASE_7` | One instruction file per phase | One at a time |
| `prompts/` | Ready-to-paste prompts: master, one per phase, session handoff, security review | Each session |

## The fastest way to start (30 minutes)

1. Read `11_FREE_IDE_AND_AI_TOOLING_GUIDE.md` and install **Git** plus **VS Code** (free).
2. Make a full backup copy of `D:\ai\JarvisAI` (Phase 0 explains how). Initialise Git so every AI edit can be undone.
3. **Do not upload your whole project folder to the AI.** Read `12_WORKING_WITH_A_FREE_AI.md` for exactly which files to share per phase and which to exclude. Your folder contains personal databases (`plugin_data`), a reminders database, voice models and 19 MB of screenshots that should not be uploaded.
4. Open `prompts/00_MASTER_PROMPT.md`, paste it as the first message of a new AI chat, then attach `01_PROJECT_AUDIT.md`.
5. Work through the phases in order, using `prompts/PROMPT_PHASE_N.md` plus the matching `phases/PHASE_N.md`.

## Order of work, and why

The order in your brief is mostly right. Two changes are recommended, because of what the code audit found:

- **Do a small "Phase 0.5" first: split testability, not features.** `sunday/core/runtime.py` is 2,661 lines with about 100 module-level global variables, and it imports audio libraries at import time. That is why your tests need the speech stack installed and why the QA harness reaches into runtime globals. Making a thin, testable "turn pipeline" (described in `05_TARGET_ARCHITECTURE.md`) before building the agent engine prevents the new engine from inheriting that fragility.
- **Move the approval system ahead of the orchestrator.** Today, confirmation is a single global slot that only accepts a spoken "yes", and the registry trusts a plain boolean `spoken_confirmation`. A multi-step planner that can request many confirmations needs a proper approval object first. It is built as the first task of Phase 2.

Resulting order: **0 → 1 → 2 (approvals first, then planner) → 3 → 5 → 4 → 6 → 7.** Computer-use (5) before voice (4) is optional; voice is more fun, but file/browser tools give the planner things to do, which makes Phase 6 meaningful. You may swap 4 and 5 freely.

## What was and was not verified in this audit

Verified by me, directly:
- I read the runtime flow, provider router, local parser, plugin registry, plugin base/context, scheduler, agent loader and profiles, memory plugin schema, apps plugin, system plugin, QA harness, status report, README, `.env.example`, `.gitignore`.
- I installed the pure-Python dependencies in a Linux sandbox and ran your test suite: **125 tests passed, 0 failed** (3 subtests also passed).
- I reproduced the routing behaviour of failures 0003, 0022, 0043 and 0080 by calling the local intent matcher directly, and read the code behind 0023 and 0069.
- I scanned the archive for API-key patterns: **none found**. `.env` is correctly absent and is in `.gitignore`.

NOT verified (cannot be, in my environment):
- Anything needing Windows, a microphone, speakers, WebView2, openWakeWord or Piper: wake word, STT, TTS, the HUD, window control, shutdown/restart.
- The QA harness itself (`sunday/qa/powers.py`) — it needs the full runtime and Windows facilities.
- Live provider behaviour (Groq / Gemini / OpenRouter), including whether the model IDs in your `.env.example` (for example `gemini-3.5-flash-lite` and `google/gemma-4-26b-a4b-it:free`) exist or are still free. Check these yourself with `providers.py`, as your README already says.
- Latency numbers. None are claimed here.

Your own `docs/POWERS_STATUS.md` (93 / 6 / 1) is treated as a starting point. It is a QA of *the first 100 of 1,000* catalogue entries only, and "working" there means "the tool ran in a test", not "useful in daily life".

## Honest framing of the end goal

Sunday today is a **well-built command assistant**: a safe plugin registry, many small tools, a decent voice loop, a nice HUD. It is not yet an **agent**: it cannot plan, chain tools, read a tool's result and decide what to do next, or remember beyond its last 6 turns. The upgrade is real work, but it fits cleanly onto the existing registry, which is its biggest strength. Do not describe Sunday as autonomous, fully local or production-ready until the tests in `13_TESTING_STRATEGY.md` pass for those claims.
