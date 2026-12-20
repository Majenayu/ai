# Prompt — Phase 5 (Computer use)

Today's milestone: **Phase 5, milestone M__**.

Attached: `phases/PHASE_5_COMPUTER_USE.md`, `06_PERMISSIONS_AND_SAFETY_MODEL.md`, `04_SECURITY_AND_RELIABILITY_RISKS.md`, and the source files for this milestone.

Security reviewer mode — please:
1. Before any code, list the ways this toolset could be abused (by a bad model output, a malicious document, a malicious web page, or a typo) and how the design blocks each.
2. Write the abuse tests first (traversal, symlink/junction, injection characters, oversized input, denied locations, approval bypass).
3. Create **no** generic shell, "run Python", or "type anything anywhere" tool.
4. Every mutating tool gets a verify step and an audit entry.
5. Afterwards, re-read your own diff and list any place where scope, approval or audit could be skipped.
