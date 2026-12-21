# LIMITATIONS

Last updated: 2026-12-21. Companion to `docs/KNOWN_ISSUES.md` and
`docs/UPGRADE_IMPLEMENTATION.md`. This file records what Sunday does **not**
yet do, or has not yet been proven to do. Do not describe Sunday as
autonomous, fully local, fully secure, or production-ready until the
evidence rules in `SUNDAY_UPGRADE_PACK/13_TESTING_STRATEGY.md` section 6
are met.

## Verified as of 2026-12-21

- Full test suite on Python 3.12 (`.venv312`): 388 passed, 1 skipped,
  42 subtests passed. Engine tests passed 43/43 three times in a row.
- pip-audit in `.venv312`: no known vulnerabilities (was 95 findings in
  the old Python 3.10 venv; that venv remains only as a fallback).
- Secret/personal-file history check: no `.env`, `plugin_data/`,
  credentials, tokens, `chat_history.json`, `*.db`, `*.kdbx`, `*.pem`, or
  `*.key` files were ever added on any branch. This checks file names,
  not file contents.
- Backup `D:\ai\JarvisAI.zip` (965 MB) verified with zipfile testzip.

## Not yet verified on the real PC (manual checks pending)

- HUD approval hand-test: confirm tool -> approval_required -> Approve
  runs it once -> same token rejected on reuse -> dangerous tool rejects
  voice-only "yes" and requires HUD approval.
- Real voice session: wake word accuracy/false triggers, bare "yes" does
  nothing, staged confirm + "yes" runs, dangerous voice-yes rejected.
- Local speech recognition with internet off; VAD thresholds and STT
  latency/accuracy are unmeasured on the real microphone/room. The voice
  pipeline is tested primitives plus status wiring, not a verified live
  mic -> STT -> TTS loop.
- HUD panels for Unified Memory and Upgrade Status after Reload plugins;
  HUD layout at 1366x768 and 1920x1080; Approve/Deny/Cancel buttons.
- Stop/cancel during a running task; continue-after-restart; closing
  Sunday leaves no stray Python/WebView processes or DB lock files.
- KeePassXC is not installed (NEEDS SETUP): install from keepassxc.org,
  create/open the .kdbx database once, then ask Sunday to open it.
  Sunday only launches it; it never reads passwords. QA harness must be
  re-run after install (0043 should move from NEEDS SETUP to pass).
- Window control, screenshot/OCR/PDF (optional dependencies), and
  Ollama/local-model behaviour are untested on this PC.

## Known technical limitations

- Dangerous tools (e.g. shutdown, send/trash email) cannot be approved
  by voice; HUD approval is required by design.
- Web fetch has a narrow DNS-rebinding TOCTOU window: the hostname is
  resolved and validated, then the connection is made by hostname.
  Redirect targets are revalidated before following.
- Memory extraction is rule-based and will miss paraphrases; extracted
  facts go through a proposal/confirmation flow. Sensitive content
  (passwords, API keys, card numbers, etc.) is blocked and never stored.
- Token caps for injected memory context are approximate (~4 chars/token).
- Per-agent tool allowlists/scopes/limits: schema and enforcement exist,
  but values in each `agents/<id>/agent.json` are not yet assigned, and
  per-agent scenario suites/scorecards are not yet filled in.
- ICS import drops TZID and keeps times as local time; no timezone
  conversion yet.
- Planning prompt is roughly 4-6k tokens and can hit free-tier rate
  limits; planner quality with the real free model(s) is not yet
  measured over a representative goal set.
- Hung tool threads cannot be killed; crash-interrupted write steps are
  not repeated automatically.
- SpeechRecognition uses deprecated `aifc`/`audioop` modules removed in
  Python 3.13; stay on Python 3.12 until that dependency is replaced.
- Full suite takes about 65-80 seconds; there is no fast default subset
  yet.
- One test is skipped; identify it with `pytest -rs` and record why.

## Claims not yet earned

Autonomous, fully local, fully secure, production-ready. Each needs the
manual verification, independent security review, and daily-use evidence
described in pack 2 (SUNDAY_NEXT_STEPS_PACK) phases 8-9.
