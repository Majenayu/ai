# 12 — WORKING WITH A FREE AI (SMALL CONTEXT, LIMITED MESSAGES)

Free AI tools have small context windows, message caps and weaker reasoning. Your project is large (the runtime alone is ~105 KB). The method below keeps each request small and verifiable.

## 1. What to upload — and what never to upload

**Make a trimmed copy** of the project for sharing (do not share the live folder). 

Include: `sunday/` (all `.py`), `plugins/*/plugin.json` and `plugins/*/*.py`, `agents/*/agent.json`, `tests/`, `docs/AGENTS.md`, `docs/PLUGINS.md`, `docs/POWERS_STATUS.md`, `README.md`, `requirements.txt`, `.env.example`, `.gitignore`, `Start_Sunday.bat`, `assistant1.py`, `gui.py`, `gui_state.py`, and this pack.

**Exclude** (personal, large, or useless to an AI): `plugin_data/` (real reminders/health databases), `scheduled_jobs.json`, `plugin_activity.json`, `sunday_status.json`, `sunday_settings.json`, `chat_history.json`, `.env`, `credentials*`, `token*`, `voices/` (models), `ui/screenshots/` (about 15 MB of the 19 MB zip), `ui/fonts/`, `legacy/`, `list.txt` (63 KB; attach only a few lines when needed), `docs/POWER_GROUPS.md` (84 KB), `power_groups.json` (164 KB), `bat_*.txt`, `*.log`.

Result: a sharing zip well under 1 MB of text. If you have a chat AI that only accepts pasted text, paste only the files named in each phase file under "Files to give the AI".

## 2. The loop (one change at a time)

1. **Start a fresh chat** for each milestone. Long chats drift and forget.
2. Paste `prompts/00_MASTER_PROMPT.md`, then the phase prompt.
3. Attach only: the phase file, `01_PROJECT_AUDIT.md` (or just the section you need), and the **2–4 source files** the milestone names.
4. Ask for **one deliverable**: "write the failing test", then "write the fix", then "explain the diff".
5. Copy the result into your editor on a Git branch. Run the tests.
6. If tests fail, paste **only the failure output** and the changed function back into the chat. Do not paste the whole project again.
7. When green, commit with a clear message, tick `14_PROGRESS_TRACKER.md`, and begin the next milestone in a new chat.

## 3. Keeping the AI honest (paste these rules into every new chat)

- "Show the failing test first. Do not claim a fix works until I paste the passing output."
- "If you are not sure how a file works, ask me to paste it — do not guess."
- "List every file you will change before changing it."
- "Do not rewrite whole files; give me a minimal diff."
- "No new dependency without telling me its licence, size, whether it is local and whether it needs an account."
- "No hard-coded success messages. A result must come from a real tool run."
- "Never ask me for API keys or personal data."

## 4. Context-saving techniques

- **Summarise as you go.** At the end of a session, ask the AI to produce a 10-line "state of the project" note and paste it into the next chat's first message (also store it in `docs/WORK_LOG.md`).
- **Give signatures, not bodies.** When you need the AI to call a function it hasn't seen, paste just the function signature and docstring.
- **Use the outline files.** Doc 01 and doc 05 were written so the AI can orient itself without reading 100 KB of source.
- **Split big files in conversation, not on disk.** For `runtime.py`, give the AI 150–300 lines at a time (the line ranges are listed in `phases/PHASE_0` and the audit).
- **Ask for checklists, not essays.**

## 5. When free quotas run out

Rotate: free cloud keys (Gemini/OpenRouter/Groq) → local Ollama model → continue by yourself with the phase checklists. Phases 0, 1 and 6 are largely mechanical and suit weaker models. Phases 2, 5 and the security review are where a strong model matters — save your best quota for those, and always review diffs yourself.

## 6. Reviewing AI-written code without being an expert

Ask the AI, after each change:
1. "What can go wrong with this change?"
2. "What test proves it works, and what test proves it fails safely?"
3. "Does this change touch permissions, file paths, network, or subprocess? Explain each."
4. "Which existing behaviour could this break?"
Then run the tests. If the answer to 3 is "yes", read that part of the diff line by line.

## 7. What not to do

- Don't ask for "the whole upgrade" in one prompt.
- Don't let two different AI chats edit the same file at once.
- Don't merge to your main branch without a green test run.
- Don't accept a test that was weakened to pass without understanding why.
- Don't trust a statement like "all tests pass" unless you saw the output.
