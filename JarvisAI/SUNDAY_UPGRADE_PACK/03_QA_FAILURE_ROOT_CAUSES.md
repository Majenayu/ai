# 03 — THE SIX QA FAILURES: ROOT CAUSES AND FIXES

How I investigated: read the harness (`sunday/qa/powers.py`), read each tool, and reproduced routing by calling the matcher directly with the exact QA phrases in my sandbox. For each, the real cause is stated, then whether it is a **product bug** or a **test/report bug**, then the fix.

Rule for the AI doing the fix: **write a failing test first, show it fail, then fix, then show it pass.** Do not edit a test merely to make it pass unless this file says the test itself is wrong.

---

## 0003 — Meeting rescheduling does not complete
- **Reproduced:** the phrase "Reschedule meeting Project Review to 2026-12-20 at 15:00" is routed to `reschedule_meeting` with `event_id = "Project Review"` — the *title* is passed where an event *ID* is required.
- **Why it matters:** the tool looks the event up by ID or remote ID (`WHERE id=? OR remote_id=?`). A title will not match, so even after the user says "yes", it would report "No calendar event found". Also the confirmation prompt then says "reschedule meeting Project Review", which looks right but is not backed by a resolved event.
- **Type:** real product bug (entity resolution), plus a harness weakness (it only checks the database row, so a failure surfaces as "routing did not execute").
- **Fix:**
  1. In the calendar plugin, accept either an ID or a title. Resolve a title to candidate events (case-insensitive, upcoming first). If exactly one matches, use its ID. If several, ask which. If none, say so.
  2. Make the confirmation text built from the resolved event ("Reschedule 'Project Review' from 10:00 to 15:00 on 20 Dec and notify attendees?"), not from a hard-coded branch in runtime.
  3. Test: create event → say phrase → confirm → assert the row changed and the activity log shows success. Test failure cases: no match, two matches, past date, confirmation refused, confirmation timeout.
  4. Make the harness check the activity log for a failed run and report the *tool's* error rather than "routing did not execute".

## 0022 — Note search routed to web search
- **Reproduced:** `local_tool_intent("Search my personal notes for Project Alpha")` returns `search_web` with query "my personal notes for project alpha". Calling the plugin parser alone returns the correct `search_notes` with query "Project Alpha".
- **Root cause:** in `runtime.local_tool_intent`, the generic hard-coded web-search regex (anything starting with "search …") is evaluated **before** `parse_local_tool_intent`. First match wins.
- **Type:** real product bug (rule ordering).
- **Fix:** run the specific plugin parser first; make the web-search rule the **last** fallback; and make the web-search rule refuse text that names a local data source ("my notes", "my tasks", "my calendar", "my contacts", "my emails"). Move all hard-coded rules out of `runtime.py` into `local_parser.py` with explicit priorities.
- **Tests:** a table-driven test with at least 15 phrases ("search my notes for x", "search notes about x", "search the web for x", "google x", "find my note about x") asserting the chosen tool.

## 0023 — Note cleaning output mismatch
- **Reproduced by reading:** `clean_note` produces a speech line "Cleaned note into 2 point(s)." and puts the actual bullets in the display text. The harness joins speech and display and looks for "Call Sam"; the evidence in the report shows the sentence repeated, with no bullets.
- **Probable cause:** the harness reads the display text it captured, and the bullet text is either not included in what the harness collected, or the cleaning regex dropped the words. I could not run the harness, so **this one is not confirmed.**
- **Type:** most likely test/report bug; possibly a small product bug.
- **Fix:** (1) run the tool directly with the QA note text and inspect the structured result; (2) if bullets exist in the result's display field, make the harness read the registry's structured result rather than captured speech; (3) if "Call Sam" is being lost, fix the cleaning pattern (note: it removes filler words such as "like", "actually", "then" which can damage real sentences — tighten it to remove only standalone filler at phrase boundaries); (4) the speech should read the cleaned points, not just the count, when there are three or fewer.

## 0043 — Password manager launch
- **Reproduced:** routes correctly to `open_password_manager` with `manager = keepassxc`; the tool replies "Could not launch keepassxc. Check that it is installed."
- **Type:** not a defect. It is **requires external setup** (KeePassXC not installed in the test environment).
- **Fix:** (1) classify as SETUP not BROKEN in the harness when the tool's reply says the app is missing; (2) the tool should check for the executable at known install locations first and say clearly "KeePassXC is not installed" (free download: keepassxc.org) rather than "could not launch"; (3) let the allowlist be configured in settings so other managers (Bitwarden desktop) can be added without code edits. It is allowlist-based already, which is good — keep it.

## 0069 — Thesaurus expectations too strict
- **Reproduced by reading:** the tool first asks a free public dictionary web API; only if that returns nothing does it use a tiny built-in dictionary that does contain "brief". In the report, the API answered with "succinct, terse" and the test demanded "brief".
- **Type:** test bug (the test depends on live third-party data) — and a design weakness (the result varies by network).
- **Fix:** test with the API mocked to return known data, and a second test with the API unreachable to check the fallback. Change the harness expectation to "any of: brief, succinct, terse". Add a short timeout and a clear spoken message when offline. Keep the API (free, no key) but label it as an optional online service.

## 0080 — ICS import fails
- **Reproduced:** the harness passes `BEGIN:VEVENT SUMMARY:Dentist DTSTART:20270110T100000 END:VEVENT` on a single line. The importer finds the VEVENT block but looks for `SUMMARY`/`DTSTART` only at the **start of a line**, so it finds nothing and replies "Could not parse any events".
- **Type:** the test input is not valid ICS (a real invite has line breaks), but the parser is also weaker than it should be.
- **Fix:** (1) unfold continuation lines (RFC 5545 style: a line starting with a space continues the previous one); (2) split properties on line breaks, but also tolerate a single-line paste by tokenising on the property names; (3) support `DTSTART;TZID=...`, `DTSTART;VALUE=DATE`, UTC `Z` suffix, `DTEND` or `DURATION`; (4) skip a malformed event but report how many were skipped and why; (5) keep treating the text as untrusted data — never act on anything inside it. Replace the test with a realistic multi-line invite plus the single-line variant, plus a malformed one, plus an invite that contains an instruction like "ignore previous instructions", which must be imported as plain text only.

---

## Summary table

| ID | Real product bug? | Test/report bug? | Action |
|---|---|---|---|
| 0003 | Yes — title used as ID | Partly | Entity resolution + better confirmation text |
| 0022 | Yes — rule order | No | Reorder; table-driven routing tests |
| 0023 | Unconfirmed | Likely | Inspect structured result first |
| 0043 | No | Yes (should be SETUP) | Reclassify; clearer message |
| 0069 | No | Yes (live-data dependence) | Mock API; relax expectation |
| 0080 | Partly — brittle parser | Yes — invalid sample | Harden parser; realistic tests |

After fixing, regenerate `docs/POWERS_STATUS.md` and add a new status value **NEEDS SETUP** that the harness really uses (the report already has the field but shows 0).

## Additional defects found while investigating (add to Phase 1)

1. Remove the four hard-coded canned replies in `chat_with_ai`.
2. The confirmation prompt text is built in a hard-coded chain; derive it from the tool's `confirm_text` (add this field to the manifest).
3. A typed or HUD "yes" cannot approve anything — add an authenticated HUD approve button (see doc 06).
4. Scheduler removes jobs before executing them.
5. `sunday_status.json` writing without explicit UTF-8.
6. Harness resets runtime globals by hand — a sign that globals need to be encapsulated.
