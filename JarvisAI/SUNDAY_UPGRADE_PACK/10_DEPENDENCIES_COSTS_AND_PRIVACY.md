# 10 — DEPENDENCIES, COSTS AND PRIVACY

For every item: **Local?** (runs on your PC), **Free?**, **Limits**, **Account/key?**, **Charge risk**. "Verify" means: check the project's current page before relying on it; free tiers and licences change.

## A. Already in your project

| Dependency | Local | Free | Limits / notes | Account | Charge risk |
|---|---|---|---|---|---|
| Python 3.10–3.12 | Yes | Yes | The `.bat` file targets 3.10–3.12; PyAudio wheel availability depends on version | No | None |
| numpy, onnxruntime, openwakeword==0.4.0 | Yes | Yes (open source) | Wake-word model "hey jarvis" | No | None |
| PyAudio, sounddevice | Yes | Yes | PyAudio install can fail on new Python versions | No | None |
| piper-tts + voice models | Yes | Yes — verify licence of the package and each voice | Voice `.onnx` files are **not** in your zip (only `.json`); download again | No | None |
| pyttsx3 / Windows SAPI | Yes | Yes | Fallback voice | No | None |
| SpeechRecognition → Google web STT | **No (online)** | Free but unofficial and not guaranteed | Rate limits/changes possible; needs internet | No | None known |
| Groq Whisper (optional) | No | Free tier exists; **paid pricing also exists** per your own README | Limits per account | API key | **Possible** if you exceed free usage or add billing — keep off by default |
| Groq / Gemini / OpenRouter chat | No | Free tiers exist with limits and model churn | Rate limits (429), models retired, data leaves your PC | API keys | Possible if a key is attached to a billed account; verify |
| Ollama endpoint support | Yes | Yes | Already in `providers.py`; not documented | No | None |
| pygetwindow, pycaw | Yes | Yes | Windows only | No | None |
| pywebview + Edge WebView2 | Yes | Yes (WebView2 runtime is free from Microsoft) | Windows 10/11 | No | None |
| psutil, pillow | Yes | Yes | — | No | None |
| google-api-python-client, google-auth-* | Local library, **talks to Google** | Library free; Gmail/Calendar API free within quota | OAuth setup; `credentials.json`/`token.json` must never be shared | Google Cloud project (no card required for basic OAuth use, verify) | Low |
| cryptography | Yes | Yes | Vault | No | None |
| holidays | Yes | Yes | Offline dataset | No | None |
| OpenStreetMap services (maps plugin) | No | Free with usage policies (Nominatim: low request rate, identifying User-Agent — your code already supports a contact email) | Heavy use violates policy | No | None |
| Free dictionary web API (thesaurus) | No | Free, no key | Availability not guaranteed | No | None |

## B. Proposed new dependencies

| Dependency | Purpose | Local | Free | Limits/Notes | Account | Charge risk | Phase |
|---|---|---|---|---|---|---|---|
| pytest (already used), pytest-timeout, pytest-cov | Testing | Yes | Yes | — | No | None | 0 |
| ruff | Lint/format | Yes | Yes | — | No | None | 0 |
| pip-audit | Dependency vulnerability scan | Needs internet to fetch advisories | Yes | — | No | None | 0 |
| gitleaks or detect-secrets | Secret scanning | Yes | Yes | — | No | None | 0 |
| Git for Windows | Version control and safety net | Yes | Yes | — | No (GitHub optional; keep repo **private** or local only) | None | 0 |
| SQLite (built into Python), FTS5 | Memory, tasks, audit | Yes | Yes | FTS5 availability is normally included; verify at runtime | No | None | 2–3 |
| `jsonschema` or `pydantic` | Strict validation of plans and results | Yes | Yes (MIT) | Choose one | No | None | 2 |
| `faster-whisper` | Local STT | Yes | Yes (MIT) | Model download once (hundreds of MB) | No | None | 4 |
| `vosk` | Light offline STT | Yes | Yes (Apache-2.0) | Small model download | No | None | 4 |
| `silero-vad` (or `webrtcvad`) | VAD | Yes | Yes | Silero may pull PyTorch unless the ONNX route is used — check size before choosing | No | None | 4 |
| Ollama | Local LLM runtime | Yes | Yes | Models are large downloads; per-model licence | No | None | 4 |
| Sentence-embedding model (optional) | Semantic memory | Yes | Yes | A few hundred MB; extra libraries | No | None | 3 (optional) |
| `pytesseract` + Tesseract OCR | Screen/doc text | Yes | Yes (Apache-2.0) | Separate Windows installer | No | None | 5 |
| `rapidocr-onnxruntime` or Windows built-in OCR | Alternative OCR without Tesseract install | Yes | Yes | Evaluate accuracy | No | None | 5 |
| `pypdf`, `python-docx`, `openpyxl`, `python-pptx` | Read/create documents for the "report → presentation" workflow | Yes | Yes | — | No | None | 5 |
| `watchdog` | Folder monitoring (Radar) | Yes | Yes | — | No | None | 6 |
| `trafilatura` or `beautifulsoup4` + `requests` | Web page text extraction (Scout) | Yes (fetches pages) | Yes | Respect robots.txt and rate limits | No | None | 5/6 |
| Playwright (optional) | Controlled browser automation | Yes | Yes | Downloads browser binaries; start with simple fetch instead | No | None | 5 (optional) |
| `pywinauto` or `uiautomation` | Windows app automation | Yes | Yes | Fragile per app; start with allowlisted apps | No | None | 5 (optional) |
| GitPython or plain `git` through a fixed command template | Git operations | Yes | Yes | Prefer fixed templates over a library | No | None | 5/6 |

**Services to avoid as mandatory dependencies:** paid APIs, any service needing a credit card, any cloud vision API for screen content.

## C. Privacy summary (what leaves your PC)

| Data | Leaves PC? | When |
|---|---|---|
| Voice audio | Yes, to Google, unless local STT is enabled | Every command today |
| Chat text, tool lists, memory snippets in prompts | Yes, to whichever cloud model answers | Every chat/classification turn today; **Local-only mode** will prevent this |
| Screenshots / file contents | **No** by default (planned) | Only if you explicitly allow a cloud vision/LLM |
| Mail and calendar data | To/from Google through your own OAuth | When those plugins run |
| Contacts, notes, reminders, memory | No | Stored locally |
| Telemetry | None found | Verify after each dependency addition |

## D. Cost rules for the AI helper to follow

1. Never add a dependency that requires payment or a credit card.
2. State licence, size, and local/online for each package before adding it.
3. Prefer the standard library when it is enough.
4. Pin versions in `requirements.txt` after Phase 0, and keep optional heavy packages in a separate `requirements-optional.txt`.
5. Never place keys, tokens or personal data in code, tests, docs or logs.
