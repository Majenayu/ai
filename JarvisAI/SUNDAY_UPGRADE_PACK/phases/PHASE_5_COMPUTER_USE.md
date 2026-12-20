# PHASE 5 — SAFE COMPUTER-USE CAPABILITIES

**Goal:** file, document, browser, screen and developer workflows on Windows, all inside scoped permissions, approvals and audit logs.
**Prerequisites:** Phase 2 M1–M2 (approvals, permissions, audit, task store). **Do not start before these exist.**
**Branch:** `phase-5-computer`. Build each toolset as a normal plugin (manifest + handlers) so it inherits validation, kill switch and logging.

## Files to give the AI
`06_PERMISSIONS_AND_SAFETY_MODEL.md`, `04_SECURITY_AND_RELIABILITY_RISKS.md` (Part 2), `08_AGENT_SPECIFICATIONS.md` (Pilot, Forge, Scout rows), `docs/PLUGINS.md`, `plugins/apps/actions.py`, `plugins/apps/plugin.json`, `plugins/_template/*`, `sunday/plugins/registry.py`, `sunday/plugins/manifest.py`.

## Milestones (each ends with security tests)

### M1 — Scope configuration
A settings file you own (not writable by any tool) defining: approved folders (read / read-write), denied patterns, approved apps, approved commands, allowed sites, local-only switch. A **path guard** library: normalise, resolve real path (follow symlinks and Windows junctions), reject `..` escapes, reject UNC/device paths, reject denied locations, reject over-long or reserved names, case-insensitive comparison on Windows. Tests: traversal, symlink/junction escape, 8.3 short names, mixed slashes, alternate data streams, drive-letter changes, case variants.

### M2 — Files plugin
Tools: list folder, search files (name, then content for text), read text file (size-capped, encoding-safe), file info, create file, write/append with preview, copy, move/rename, create folder, **delete to a quarantine folder inside the workspace** (not the Recycle Bin at first; restore tool included), hash verify. Risk: read=safe; create inside workspace=low; overwrite/move/copy over existing=confirm; delete or anything outside scope=dangerous/forbidden. Each mutating tool declares a **verify hook** (exists, size, hash). Content from files is untrusted data.
Tests: every risk transition; collision handling; huge file; binary file; locked file; Unicode names; cancel mid-copy.

### M3 — Document tools
Read PDF, DOCX, XLSX, PPTX text (pypdf, python-docx, openpyxl, python-pptx); write DOCX/PPTX/XLSX from structured content; summarisation is done by the model on the extracted text (labelled untrusted). Size and page limits. Tests with small sample documents and a malicious-content sample.

### M4 — Screenshot and screen understanding
Screenshot of the screen or a window region (existing screenshot tool extended). **Local OCR first** (Tesseract or an ONNX OCR). Optional local vision model later. Cloud vision disabled unless you enable it and the HUD shows what is sent. Mask known secret regions (password manager window, address bar with tokens) if feasible; at minimum, refuse to capture windows in a deny list. Tests with synthetic images.

### M5 — Application control
Make the app allowlist configuration-driven (name → paths, window titles), with launch/focus/close/minimise/maximise via `pygetwindow` for ordinary windows. Close requires confirmation (already). Optional UI automation (`pywinauto`/`uiautomation`) for **specific allowlisted apps** only, with a narrow set of actions (e.g. Notepad "type text"), never blind keystroke injection into arbitrary windows. Window titles are untrusted text.

### M6 — Browser and web content
Phase-5 minimum: **fetch and extract page text** (requests + trafilatura/BeautifulSoup) with size/time limits, redirect limits, robots.txt respect, domain allow/deny, no cookies, no credentials, no downloads auto-opened. Open a URL in the user's browser (confirm for non-allowlisted domains). Optional: list open tabs only if you can do it without installing a browser extension; otherwise skip and document. Page content is untrusted; links in content are never followed without a planner step justified by the user's goal.
Tests with local test pages containing injection text.

### M7 — Approved command templates
A named command = fixed executable + fixed arguments + typed parameters (validated), working directory limited to an approved project, no shell, timeout, output cap, environment scrubbed of secrets. Examples: run tests in project X; show Git status; check Python version. **No free-text shell tool will be created.** Tests: parameter injection attempts (`;`, `&&`, backticks, newlines, `%VAR%`), timeout, output flood.

### M8 — Developer (Forge) toolset
Read-only first: open project (must be an approved folder), project tree, search code, read file ranges, run approved tests, parse failures into a structured summary, Git status/diff/log. Then write operations with approval: **propose patch** (diff generated and shown), **apply patch** (confirm; automatic backup; refuses if the working tree changed since the diff), run tests again and report. Git commit only with approval and only on a non-main branch; **no push, no force, no history rewrite, no reset --hard**. Work on a branch or a copy.
Tests on a throwaway fixture repository created in a temp folder.

### M9 — Long-running task monitoring
A monitored job record (command template or engine task) with progress, last output lines, and completion notice by voice/HUD. Cancel kills the process tree. Uses the scheduler/Radar mechanism later.

### M10 — Audit verification
For each toolset, a test compares the final report of a task with the audit log and the filesystem: everything claimed is true, everything changed is reported.

## Example workflow to demonstrate (the one in your brief)
"Find the report in my documents, summarise it, create a presentation and save it in my project folder."
Expected plan: search files (Documents, read-only) → if several matches, **ask which** → read document → summarise → create PPTX in workspace (low) → copy to project folder (confirm, since outside workspace) → verify (exists, size, can be re-opened) → report. Failure variants: no match → ask for name; file unreadable → replan or report; project folder not approved → ask you to add it to the scope config; approval denied → stop and report the PPTX location in the workspace.

## Acceptance criteria
- All path-guard, injection and command-template tests pass.
- The example workflow completes on your PC with a verified report; each failure variant behaves as described.
- No tool can read `.env`, credential files or system folders even if asked and even if approved.
- Audit log reconciles with filesystem changes.

## Pitfalls
- Don't implement a generic "run command" or "run Python" tool — ever.
- Don't auto-approve based on the model's confidence.
- Don't let the planner write file paths from untrusted content without validation and approval.
- Don't operate on your only copy of anything; the quarantine and backup mechanisms are part of the feature.
