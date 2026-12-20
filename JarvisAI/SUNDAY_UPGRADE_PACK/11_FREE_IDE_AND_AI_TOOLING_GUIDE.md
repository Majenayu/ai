# 11 — FREE IDE AND AI TOOLING GUIDE

Free tiers change often. The figures below are what 2026 comparison articles reported when I searched on 19 Dec 2026; **treat them as indicative and check each tool's own pricing page.** One reported shift worth knowing: Google closed its Gemini Code Assist IDE extensions for individuals in June 2026 and pointed users to its Antigravity IDE, which has a limited free tier — so any older tutorial may be out of date.

## 1. What you need, in layers

1. **A normal editor** (always free) — where files live and tests run.
2. **Git** — your undo button. This matters more than any AI tool.
3. **An AI helper** — one of three styles: (a) AI built into an editor, (b) an open-source agent that plugs into your editor and uses a free model key or a local model, (c) a free chat AI you paste into.
4. **A model source** — a free cloud key, or a local model through Ollama.

## 2. Recommended setup (all free)

| Layer | Pick | Why | Cost/limits |
|---|---|---|---|
| Editor | **Visual Studio Code** | Free, huge extension ecosystem, good Python and Git support, works with every AI tool below | Free |
| Version control | **Git for Windows** (+ VS Code's built-in Git panel) | Every AI edit becomes a reviewable, revertable change | Free |
| Python tooling | VS Code **Python** extension, **Ruff**, **pytest** | Run Sunday's tests with one click | Free |
| AI in the editor (autocomplete + chat) | **GitHub Copilot Free** | Easiest start, no card; reported 2026 limits were about 2,000 completions and 50 chat/agent requests per month | Limited monthly quota |
| AI agent that edits files | **Cline** (VS Code extension, open source) *or* **Continue** (open source) | They can read your project, propose diffs and run tests **with your approval at each step**; you supply the model | The tool is free; you pay only for inference — use free keys or local models |
| Free cloud model keys | **Google AI Studio (Gemini) free tier**, **OpenRouter free models**, **Groq free tier** | You already use these providers in Sunday, so you already know the process | Rate limits; model IDs change; keys are personal — never paste them into chats or commit them |
| Local model | **Ollama** + a 7–9B coder/instruct model if hardware allows (see doc 09) | Works offline, no limits, no keys | Needs RAM/GPU; slower and weaker than cloud models |
| Agent-first IDEs (optional) | **Google Antigravity** (free individual plan, credit-limited), **Kiro** (small monthly free credits), **Cursor Hobby**, **Windsurf/Devin Desktop free plan**, **OpenCode** (open-source terminal agent) | Stronger agent workflows for bigger refactors | Credits run out fast for heavy use — reported as a week or two of active use for some; check each pricing page |

**My recommendation for you:** VS Code + Git + Ruff + pytest + **Cline or Continue** + one free cloud key (Gemini free tier or OpenRouter free models) + GitHub Copilot Free for autocomplete. Add **Ollama** later, mainly so you can work when you run out of free quota. Try one agent IDE (Antigravity) for a hard refactor such as the Phase 2 engine, using the free credits wisely.

## 3. If you will only use a free *chat* AI (paste-and-apply loop)

This is slower but works with any free AI. Read `12_WORKING_WITH_A_FREE_AI.md` — it explains the one-file-at-a-time method, what to upload, how to keep conversations short, and how to verify each change with tests. In this mode the **tests are the real engineer**; the AI only proposes changes.

## 4. Setup checklist (Windows)

1. Install **Python 3.11** (3.10–3.12 supported by your batch file). Tick "Add to PATH".
2. Install **Git for Windows**. Then in your project folder run `git init`, and make a first commit **after** confirming `.gitignore` excludes `.env`, `plugin_data/`, `voices/`, `*.db`, `credentials*`, `token*`, `chat_history.json`, `sunday_*.json`. (Your `.gitignore` already covers most; `*.db` is covered by `plugin_data/`.)
3. Install **VS Code**, then extensions: Python, Pylance, Ruff, GitLens (optional), and your AI extension.
4. Create the virtual environment with `py -3.11 -m venv .venv`, activate it, `pip install -r requirements.txt`, then `pip install pytest ruff`.
5. In VS Code choose the `.venv` interpreter; open the Testing panel; confirm the existing 125 tests are discovered.
6. Copy `.env.example` to `.env`; add keys yourself; never paste them into an AI chat.
7. Create a **private** GitHub repository only if you want a remote backup (optional). Never make it public while personal data could be inside.
8. Optional but recommended: a secret-scanning pre-commit hook (gitleaks or detect-secrets).
9. Install **Ollama** only after Phase 3, unless you want a local fallback sooner.

## 5. Safety rules when an AI edits your code

- Work on a **Git branch per milestone** (for example `phase-1-fixes`).
- Make the AI show a **diff** before applying; read it; apply only what you understand.
- Run tests after **every** change.
- If something breaks and you cannot fix it in two tries, revert the commit and restart the step with a smaller request.
- Never let any AI tool run shell commands unattended on this project. In Cline/Continue/agent IDEs, keep "auto-approve" **off**.
- Never give an AI tool your `.env` or token files. Add them to the tool's ignore list.
- Do not let AI helpers commit or push without you reading the diff.

## 6. How the pieces map to the phases

| Phase | Best tool combination |
|---|---|
| 0 Baseline | VS Code, Git, terminal, your own hands |
| 1 Repairs | Chat AI or Cline; small, test-first edits |
| 2 Engine | Agent IDE or Cline with a strong cloud model; this is the hardest phase — spend your best model quota here |
| 3 Memory | Cline/Continue; moderate |
| 4 Voice/local AI | Mostly installs and measurements on your PC; AI helps with glue code |
| 5 Computer use | Cline with careful approvals; security review prompts |
| 6 Agents | Mostly configuration plus small plugins; chat AI is enough |
| 7 Polish | Any |
