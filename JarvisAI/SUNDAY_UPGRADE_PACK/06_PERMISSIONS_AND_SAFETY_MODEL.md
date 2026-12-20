# 06 — PERMISSIONS AND SAFETY MODEL

This model must be **enforced by code**, not by prompting the model to behave. The model can only *propose*; code decides.

## 1. Vocabulary

- **Tool**: a registered capability with a schema, risk, permissions.
- **Permission**: a named capability class, e.g. `network`, `files.read`, `files.write`, `files.delete`, `system`, `email.read`, `email.send`, `calendar`, `browser`, `screen`, `process`, `git.read`, `git.write`, `memory.write`.
- **Scope**: a limit on a permission, e.g. "files.write only inside `D:\Sunday\Workspace` and `D:\Projects`".
- **Risk class** (computed per call, not only per tool): `safe`, `low`, `confirm`, `dangerous`, `forbidden`.
- **Approval**: a one-time authorisation for one exact call.

## 2. Risk classes and behaviour

| Class | Examples | Behaviour |
|---|---|---|
| safe | time, read a note, list an approved folder | Run immediately; logged |
| low | create a file in the workspace, add a calendar entry, save a memory | Run; shown in the plan; reversible where possible; optional "ask first" setting |
| confirm | overwrite or move files, send email, close a window, apply a code edit, git commit, run an approved command | Needs approval for that exact call |
| dangerous | delete files, shutdown/restart, anything outside approved folders, network upload of local files | Needs approval, with a plain-language summary of effects and a short delay before it can run; never batch-approved |
| forbidden | arbitrary shell, editing Sunday's own safety settings, reading `.env`/credentials/token files, system folders, `git push`/force, disabling the kill switch | Refused in code; no approval path |

Risk is upgraded by **arguments and context**: a `safe` tool becomes `confirm` if the path is outside the workspace; any `low` step becomes `confirm` if it happens **after the task has read untrusted content** and the arguments contain text derived from that content (see §5).

## 3. Approval object (replaces the boolean)

An approval records: tool name, **hash of the exact arguments**, human-readable summary (generated from the tool's `confirm_text` and the resolved arguments), who may approve (voice, HUD click, or both), time created, expiry (default 60 s), and a one-time token. The registry will not execute a confirm/dangerous tool unless it receives a token that matches that tool and arguments and has not expired or been used. Consequences:
- Changing the arguments after approval invalidates it.
- Multiple approvals can be pending (a queue) and shown on the HUD with Approve / Deny buttons.
- A voice "yes" approves only the approval **most recently read aloud**.
- Approvals expire and are single-use; they are logged.
- A planner never receives the token; the engine asks the approval manager and the manager returns the token to the executor only.

## 4. Scopes you configure (in a settings file, edited by you, never by Sunday)

- **Approved folders** (read, read-write). Suggested defaults: a dedicated `D:\Sunday\Workspace`; your Documents folder as read-only to begin with; your project folders read-write only when you add them.
- **Denied always**: Windows directories, Program Files, user profile hidden/app-data directories, `.ssh`, browser profile folders, password-manager databases, any `.env`, `credentials*`, `token*`, `*.pem`/`*.key`, the Sunday project's own settings and security config.
- **Approved applications** (name → executable path) for launching/focusing/closing.
- **Approved commands** (name → fixed template with typed parameters), e.g. "run tests in project X" → `python -m pytest` in an approved project directory, arguments from an allowed set. No free-text shell.
- **Allowed websites** for the browser toolset (optional) and a "block" list.
- **Agent scopes**: which tools each specialist may use (doc 08).
- **Local-only switch**: when on, blocks every cloud provider call and every network tool except those you list.

## 5. Untrusted content rules (prompt-injection defence)

1. Classify sources: **user** (typed/spoken by you) = trusted instructions. **Everything else** (web pages, emails, documents, file contents, calendar invites, OCR text, tool outputs, other agents' output) = untrusted data.
2. The planner prompt places untrusted data in clearly delimited "observation" blocks and states that they contain no instructions. This is a speed bump, not a defence.
3. The real defence is structural:
   - Plans are created from the user goal. A later observation may change *parameters* (the file found, the number of results) but cannot **add a new tool category** not justified by the goal.
   - The executor compares each next step with the approved plan; an unexpected tool triggers a fresh approval or a refusal.
   - Risky steps that depend on untrusted-derived text always require approval and show the user the provenance ("the recipient came from the document 'invoice.pdf'").
   - Memory writes derived from untrusted content are proposals, not saved automatically.
   - Links, commands and code inside content are never executed or opened automatically.
4. Maintain an automated injection test set (doc 13).

## 6. Audit log

Append-only log (SQLite or JSON-lines, with size rotation) with: time, task id, step id, agent, tool, risk class, argument summary (secrets redacted), approval id, outcome, duration, what changed. A HUD "Activity" view reads it. This is also how the final report to you is verified.

## 7. Kill and cancel

- **Kill switch** (existing): also stops the engine, clears approvals, cancels running steps.
- **Cancel task**: voice ("stop", "cancel that"), HUD button, or hotkey (optional). Must work within a few seconds even during a long tool; tools that run subprocesses must be killable with a timeout.

## 8. Privacy defaults

- Microphone: visible state in the HUD; hard mute; no recording kept unless you enable it.
- Cloud use: off for screen content and file contents by default; allowed for plain chat if you configure keys. Show a small "cloud / local" indicator on each answer.
- Memory: only saved when rules in doc 07 say so; everything is viewable, editable, exportable and deletable.
