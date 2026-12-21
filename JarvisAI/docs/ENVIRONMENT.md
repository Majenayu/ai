# Environment

Recorded 2026-12-21 from the PC itself (Windows app) and project files.
Values marked "verify" need Majen to confirm on the PC; nothing here is a secret.

- OS: Windows 11, build 26300.9974 (26H2), x64
- Display: 1920x1080 primary, scale 1.25
- Project: `D:\ai\JarvisAI`
- Existing archive backup: `D:\ai\JarvisAI.zip` (created 2026-12-19, ~965 MB) — verify it opens/runs before relying on it
- Python: batch file expects 3.10-3.12; test output on 2026-12-19 showed the venv on Python 3.10.10 — verify current `python --version`
- Installed (from PC app list): Git Bash/Git GUI, Docker Desktop, Node.js, Python 3.10/3.12/3.13, Chrome, Edge, VS Code-family editors (Cursor, Antigravity, Kiro, WebStorm)
- Not seen in app list: KeePassXC, Ollama, Tesseract — verify; KeePassXC absence is why ability 0043 is NEEDS SETUP
- Microphone/speaker model: verify
- CPU/RAM/GPU/VRAM/free disk: verify (needed for Phase 4 local model sizing)
- AI provider keys: names only, never values — verify which providers are configured in `.env` (Groq/Gemini/OpenRouter per README)
- Model IDs that actually exist on those accounts: verify with `providers.py`

## Commands Majen runs (Muse cannot run a terminal on the PC)

```bat
cd /d D:\ai\JarvisAI
.venv\Scripts\activate
python -m pytest tests -q
python -m pip freeze > requirements.lock.txt
python -m pip_audit
```
