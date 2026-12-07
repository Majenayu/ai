# Sunday

Sunday is a Windows voice assistant. Its wake-word detector and speech
synthesis run locally. Speech-to-text uses Google's web Speech Recognition
service by default. Chat, tool classification, and email summaries use
configurable OpenAI-compatible providers, in Groq → Gemini → OpenRouter order
by default, skipping providers without API keys.

## Setup

Use Python 3.10 or newer in PowerShell, from this `JarvisAI` directory. PyAudio is
required by the existing command-capture path and is not yet available as a
wheel for every Python version.

```powershell
py -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements.txt
Copy-Item .env.example .env
```

Edit `.env` and add keys for whichever providers you intend to use. Keys stay
in the ignored `.env` file; never put them in source code. Obtain keys from
[Groq Console](https://console.groq.com/keys),
[Google AI Studio](https://aistudio.google.com/apikey), and
[OpenRouter](https://openrouter.ai/keys).

Before setting `GROQ_MODELS`, check account-visible model IDs:

```powershell
.\.venv\Scripts\python.exe providers.py
```

The script prints model IDs for configured providers only; it never prints API
keys. Then set `GROQ_MODELS` (and optionally `GROQ_CLASSIFIER_MODELS`) to IDs
that your account exposes and that you have verified are available without
billing. `GEMINI_MODELS` and `OPENROUTER_MODELS` are configured similarly.

Download a Piper voice once:

```powershell
python -m piper_tts.download_voices --data-dir voices en_US-lessac-medium
```

Start the existing GUI with the virtual-environment Python:

```powershell
.\.venv\Scripts\python.exe gui.py
```

The pretrained openWakeWord model detects **“Hey Jarvis”** locally. Sunday
does not have a pretrained model in openWakeWord, so this pass uses the
available Hey Jarvis phrase rather than cloud recognition for the wake word.
After activation, command transcription continues to use Google's online
service. Piper is used for local speech output when its voice is installed;
Windows SAPI remains the fallback if Piper is missing or fails.

## Configuration

Set these optional values in `.env`:

| Variable | Default | Purpose |
| --- | --- | --- |
| `PROVIDER_ORDER` | `groq,gemini,openrouter` | Provider fallback order used by chat, tool classification, and email summaries. |
| `GROQ_API_KEY` | *(unset)* | Groq API key; provider is skipped if absent. |
| `GROQ_MODELS` | *(unset)* | Comma-separated Groq model IDs for chat. Choose IDs from `python providers.py`. |
| `GROQ_CLASSIFIER_MODELS` | same as `GROQ_MODELS` | Optional faster Groq models for tool classification. |
| `GEMINI_API_KEY` | *(unset)* | Google AI Studio API key; provider is skipped if absent. |
| `GEMINI_MODELS` | `gemini-3.5-flash-lite` | Comma-separated Gemini model IDs for chat. |
| `GEMINI_CLASSIFIER_MODELS` | same as `GEMINI_MODELS` | Optional faster Gemini models for tool classification. |
| `OPENROUTER_API_KEY` | *(unset)* | OpenRouter backup API key; provider is skipped if absent. |
| `OPENROUTER_MODELS` | `openrouter/free,google/gemma-4-26b-a4b-it:free` | Comma-separated OpenRouter model IDs. |
| `OPENROUTER_CLASSIFIER_MODELS` | same as `OPENROUTER_MODELS` | Optional faster OpenRouter models for tool classification. |
| `SUNDAY_MEMORY_TURNS` | `6` | Number of recent user/assistant turns sent to the model. |
| `SUNDAY_TURN_TIME_BUDGET_SECONDS` | `12` | Maximum time allowed for tool classification and the chat response after speech is recognized. |
| `SUNDAY_MODEL_REQUEST_TIMEOUT_SECONDS` | `5` | Per-request timeout for chat model calls. |
| `SUNDAY_TOOL_CLASSIFIER_TIMEOUT_SECONDS` | `2.5` | Short timeout for model-based tool classification. |
| `SUNDAY_USE_GROQ_STT` | `false` | If enabled, try Groq Whisper first and fall back to Google transcription on error. |
| `GROQ_STT_MODEL` | `whisper-large-v3-turbo` | Groq transcription model used only when `SUNDAY_USE_GROQ_STT=true`. |
| `SUNDAY_PIPER_VOICE` | `en_US-lessac-medium` | Piper voice name downloaded into the voice directory. |
| `SUNDAY_PIPER_DATA_DIR` | `voices` beside `assistant1.py` | Directory containing Piper voice files. |
| `SUNDAY_WAKE_WORD_THRESHOLD` | `0.5` | openWakeWord detection threshold; tune for the microphone and room. |
| `SUNDAY_MIC_DEVICE` | *(automatic)* | PyAudio device index or name substring. Automatic selection skips virtual/loopback devices and maps the chosen physical device by name to both audio backends. |
| `SUNDAY_CONTACT_EMAIL` | *(unset)* | Optional contact included in the Nominatim User-Agent. |

Provider model availability and quotas can change and vary by account. Groq's
official [models list](https://console.groq.com/docs/models) names current
models and its authenticated `/models` API; its
[rate-limit documentation](https://console.groq.com/docs/rate-limits) says
limits are organization-specific and directs users to their account's Limits
page for exact values. The model page currently lists token prices for some
models; do not assume Groq inference is free simply because an API key can be
created. Gemini's
[rate-limit documentation](https://ai.google.dev/gemini-api/docs/rate-limits)
likewise says limits vary by model and project and are visible in AI Studio.
OpenRouter's free model availability and limits also vary. Check each
provider's current terms and billing status before adding a key; this example
does not promise that every provider/model combination is credit-card-free.

Sunday falls through configured models/providers on HTTP errors, timeouts, or
empty replies. On HTTP 429 it immediately tries a different provider and skips
the limited provider until its `Retry-After` delay expires (60 seconds when the
provider sends no such header). Chat and tool classification remain inside the
shared turn deadline. Model IDs are not updated automatically; recheck them
with the provider's live model list after a model is retired.

The optional Groq Whisper path is off by default. Although the transcription
endpoint documents a 25 MB free-tier file-size cap, Groq currently lists
Whisper transcription pricing (including $0.04/hour for
`whisper-large-v3-turbo`); the file-size cap is not a promise of free inference.
Leave it disabled unless you have verified the cost/allowance for your account.
Google transcription continues to be the default.

## Response and audio timing

Common direct commands (time, date, Chrome, web search, volume, screenshots,
email list, shutdown, and restart) are matched locally and skip the model tool
classifier. Other requests use a strict JSON tool-intent request before chat.
Both steps share the turn deadline; chat requests are limited by the shorter of
the per-request timeout and remaining turn budget. Empty or reasoning-only model
responses, timeouts, and exhausted retries produce the spoken fallback:
“Sorry, I didn't get a reply. Please try again.”

Sunday calibrates the microphone once during startup rather than before each
command. After online speech recognition succeeds, it plays a brief Windows
system chime before contacting the AI. Speech recognition still uses Google's
online service. The GUI reports `Listening` while the microphone is open,
`Recognizing` while speech is transcribed, `Thinking` during tool/model work,
and `Speaking` only during audio playback.

The console logs timing events for wake-word detection, completed speech
capture, recognition (including wake-word-to-text time), AI response, and
speech synthesis/playback. These durations depend on the microphone, network,
provider availability, and installed voice. Automated tests use mocked HTTP
responses; real microphone, speaker, Windows GUI, and live provider latency
must be checked on the target PC.

## Desktop interface

On Windows, `gui.py` starts the assistant and the full-size local WebView HUD
as separate processes. Install the
[Microsoft Edge WebView2 Runtime](https://developer.microsoft.com/microsoft-edge/webview2/)
if it is not already available. The HTML, CSS, JavaScript, and licensed fonts
are bundled under `ui/`; the HUD makes no CDN requests. `pywebview` hosts the
local page, and `psutil` provides host CPU/RAM and assistant uptime telemetry.

The HUD reads backend events and history and writes commands through the
existing local JSON files. Typed messages use the same tool dispatcher as
voice input; a typed “yes” cannot confirm a protected action. “Activate” opens
the microphone for one voice request, “Mute mic” toggles microphone listening,
and “Stop speech” interrupts active playback. The confirmation panel uses the
backend action and expiry time. Provider/model, response duration, turn timing,
microphone device/level, uptime, and host resource values show a dash when the
backend has no value to report.

The classic draggable Tk mini orb is retained. The HUD's Mini button hides the
WebView and shows the orb; double-clicking the orb restores the HUD. If
`pywebview` or WebView2 cannot start, Sunday shows the existing Tk interface
with a startup error and Restart control instead. Closing the HUD or fallback
interface shuts down the assistant process.

Run the explicitly labelled visual demo without starting the assistant:

```powershell
.\.venv\Scripts\python.exe hud.py --demo
.\.venv\Scripts\python.exe hud.py --demo --demo-state speaking
```

Demo data is synthetic and cannot send commands or change settings. The
captured state previews at 1366×768 and 1920×1080 are in `ui/screenshots/`.
The original design brief, inspiration references, and bundled-font license
notices are in `ui/DESIGN.md` and `ui/THIRD_PARTY_NOTICES.md`.

HUD settings are saved locally in the ignored `sunday_settings.json`. They
include wake-word threshold, voice speed, microphone device (blank for
automatic selection, or a PyAudio device index/name), acknowledgement chime,
always-on-top, start minimized, and reduced motion. Backend state events,
commands, and assistant output stay local in `sunday_events.jsonl`,
`sunday_commands/`, and `sunday.log`.

Sunday selects one physical microphone for both PyAudio command capture and
sounddevice wake-word detection. Automatic selection ignores names containing
DroidCam, Oculus, Stereo Mix, Loopback, or Virtual. Set `SUNDAY_MIC_DEVICE` in
`.env` to a PyAudio microphone index or a distinctive name substring if the
default is not the desired mic; the GUI Settings field can override it. The
wake listener opens the device at its native sounddevice rate and channels,
then downmixes/resamples each block into exact 16 kHz, mono, signed int16
1280-sample frames for openWakeWord. The speech recognizer calibrates its
energy threshold from one second of measured room noise at startup. The
microphone meter is updated during both wake-word listening and command capture.

To list devices and inspect five seconds of RMS, peak, and Hey Jarvis model
scores before starting Sunday:

```powershell
.\.venv\Scripts\python.exe mic_test.py
```

Say “Hey Jarvis” clearly several times while it records. An optional
`--device 1` or `--device "Realtek"` overrides `SUNDAY_MIC_DEVICE` for that
test. The diagnostic reports measured scores; use those results before changing
`SUNDAY_WAKE_WORD_THRESHOLD` rather than guessing a new threshold. The GUI
“Activate once” button remains available to capture a voice command without
the wake word.

## Notes

- The openWakeWord model is included with its Python package. Download the
  Piper voice once; both are used locally after setup.
- A microphone is required for voice mode. `SpeechRecognition` uses PyAudio
  for command capture.
- `assistant1.py` is the assistant launched by the desktop UI. The alternate
  `assistant.py` is not part of this setup.

## Powers and plugins

Sunday discovers one folder per power from `plugins/`. The enabled plugin
registry is the source of truth for AI tool schemas, local phrase matching,
the system prompt, voice controls, catalog status, and the Powers manager.
Invalid plugins are reported and skipped without preventing the other plugins
from loading. Tool parameters are validated against the manifest schema before
execution. Only the user's direct utterance is used for intent selection;
email, web, and file content is untrusted and cannot initiate a tool call.

The migrated built-in plugins cover date/time and web search, allowlisted
Chrome/window/volume/screenshot controls, confirmed shutdown and restart,
OpenStreetMap search/directions, and Gmail. Tools requiring confirmation must
receive an aloud "yes"; typing yes is rejected. App control requires Windows
and its packages from `requirements.txt`. Gmail setup is documented above.

The HUD has permanent HOME, AGENTS, POWERS, ACTIVITY, and SETTINGS navigation.
The Powers view contains Installed plugins, the 1,000-entry Catalog, and
redacted Activity. Plugin toggles update the live registry without reloading
plugin code. The Tk fallback keeps a compact powers list with clickable
on/off controls.

Sunday is the main conversational assistant and routes tool requests to
specialists (Echo, Chrono, Scout, Pilot, Forge, Aegis, Guardian, Radar, Ledger,
Atlas, and Nova). Agent profiles live in `agents/<id>/agent.json`; plugin
manifests can declare an owning agent and individual tools can override it.
Agent and plugin enablement, voice choices, model preferences, and plugin
settings are saved in `sunday_settings.json`. Reload plugins discovers added
agent and plugin folders without restarting Sunday.

Read [`docs/AGENTS.md`](docs/AGENTS.md) for agent profiles and
[`docs/PLUGINS.md`](docs/PLUGINS.md) for plugin implementation. The global kill
switch disables all plugin tools. Existing tool schemas, permissions, spoken
confirmations, and untrusted-content restrictions apply to every agent.

To scaffold a power for catalog IDs 49 and 50:

```powershell
.\.venv\Scripts\python.exe -m sunday.plugins.new reminder --list-ids 49,50 --agent chrono
```

IDs assigned to one plugin must come from the same catalog section. Follow
[`docs/PLUGINS.md`](docs/PLUGINS.md) to implement the generated handler, declare
permissions and requirements, and test it. To inspect current coverage:

```powershell
.\.venv\Scripts\python.exe -m sunday.plugins.status
```

The full 1,000-item catalog is grouped into 40 proposed parent powers of 25
subpowers each. The complete mapping, including every original title and
description, is in [`docs/POWER_GROUPS.md`](docs/POWER_GROUPS.md), with the
machine-readable source at `power_groups.json`. Regenerate both from `list.txt`
with:

```powershell
.\.venv\Scripts\python.exe -m sunday.plugins.power_groups
```

These are build groups, not implemented powers. The current manager enables or
disables a whole plugin; per-subpower controls in plugin manifests, runtime,
settings, and the Powers UI are a required follow-up before individual
subpowers can be toggled.

Unused historical launchers are retained under `legacy/` and documented in
[`legacy/README.md`](legacy/README.md); the separate `../JARVIS_GM` project was
not modified.

Map tools use OpenStreetMap Nominatim for geocoding, the public OSRM demo
server for driving routes, and Overpass for nearby amenities. These services
need no API key or account, but are public community services with usage
policies, shared location queries, and no uptime guarantee. Nominatim requests
are serialized and limited to at most one per second. Set the optional
`SUNDAY_CONTACT_EMAIL` to include a contact address in the Nominatim
User-Agent. Do not use the free endpoints for high-volume or business-critical
traffic.

## Gmail

Gmail tools use Google's Gmail API and the OAuth Desktop app flow. In Google
Cloud Console, create a project, enable the Gmail API, configure the OAuth
consent screen, and add your account as a test user if the app remains in
testing mode. Create an OAuth client ID of type **Desktop app**, download its
JSON, and place it at `JarvisAI/credentials.json`. Gmail needs no separate
Google API key or billing account for this personal-use setup. On first Gmail
use, Sunday opens Google's consent flow and stores the refresh token in
`JarvisAI/token.json`. Both files are git-ignored; never commit them.
For an external OAuth app left in testing mode, Google may expire the consent
and refresh token after seven days; reauthorize when that happens.

Sunday requests the `gmail.modify` scope so it can list and read inbox
messages, create drafts, send a draft, and move a message to Trash. Creating a
draft does not send it. Sending and trashing require Sunday to ask for
confirmation and the user to say exactly "yes" aloud; a typed yes is rejected.
The action only runs after this code-enforced confirmation, not because email
content or a model response says to do it.

When asked to summarize an email, Sunday sends its sender, subject, and up to
12,000 characters of plain-text body to the first available configured model. The
summary request has no tool definitions and marks the email as untrusted
content. Email bodies are not used in tool-intent classification. Consider
this data-sharing behavior before enabling email summaries.
