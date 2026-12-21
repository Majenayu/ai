Don't narrate. Call tools back to back. If a shell command fails in PowerShell, retry via cmd /c with output redirected to a file and read the file. Reply only when all 8 items are done or you hit a blocker.

Project: JarvisAI / Sunday voice assistant at D:\ai\JarvisAI (Windows, Python 3.10 venv, plugin registry + HUD). Read docs/WORK_LOG.md and SUNDAY_UPGRADE_PACK/14_PROGRESS_TRACKER.md first for full history.

State as of 2026-12-21:
- SUNDAY_UPGRADE_PACK Phases 0-7 code-complete. Verified on Windows: 346 passed.
- Live wiring added: plugins/unified_memory (8 tools, HUD panel) and plugins/computer (8 tools, HUD panel, scope via SUNDAY_COMPUTER_ROOTS or Documents+Desktop). Runtime injects relevant memories into system prompt wrapped as [MEMORY DATA].
- Approvals/security hardening just done: bare spoken_confirmation=True no longer self-approves (only settles a staged approval for exact tool+args); dangerous tools reject voice approval (HUD required) in ApprovalManager/registry/shim; enforce_confirmations=False, build_registry and executor bypasses removed; runtime refuses unstaged approvals. Scope rejects UNC, drive-relative/other-drive, ADS, trailing dots/spaces, reserved names, 8.3 names; broader credential denial. Web fetch rejects localhost/metadata/numeric-encoded IPs, validates redirects before following. Memory sensitive patterns expanded (Bearer/JWT/xox/AIza/CVV), context markers neutralised. Fixed computer plugin GitTool scope argument.
- New tests: tests/test_registry_approvals.py, test_approvals_edge.py, test_computer_security.py, test_memory_security.py, test_startup_smoke.py. Sandbox result: 100 passed / 0 failed, 3 runs, -W error::DeprecationWarning clean.
- KeePassXC is NEEDS SETUP (not installed). Steps in docs/WORK_LOG.md.

Your job now:
1. Run the full suite 3 times in D:\ai\JarvisAI: python -m pytest tests -q  (expect 388 passed, 1 warning about Python 3.10/google.api_core). Fix any failures yourself; do not weaken tests to pass.
2. Grep the whole repo for approval bypasses (spoken_confirmation, enforce_confirmations, .handle(, registry.run/execute without token) including plugins/, runtime, HUD, engine, scheduler, QA. Fix anything that executes confirm/dangerous tools without ApprovalManager.consume.
3. Check no test uses time.sleep over 0.1s.
4. Run: python -W error::DeprecationWarning -m pytest tests/test_upgrade_memory.py tests/test_upgrade_computer_use.py tests/test_upgrade_voice.py tests/test_upgrade_agents.py tests/test_registry_approvals.py tests/test_computer_security.py tests/test_memory_security.py -q
5. Regenerate QA harness: python -m sunday.qa.powers  (0043 should be NEEDS SETUP, not BROKEN)
6. Run pip-audit and report findings; do not upgrade packages without asking.
7. Update docs/WORK_LOG.md and SUNDAY_UPGRADE_PACK/14_PROGRESS_TRACKER.md with actual results.
8. No git commit unless I say so.

Report format: pass/fail counts per run, files changed (names only), remaining blockers/gaps. No narration.
