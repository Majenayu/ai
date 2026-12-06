# Sunday

Sunday is a Windows voice assistant. Its wake-word detector and speech
synthesis run locally. Speech-to-text for commands still uses Google's web
Speech Recognition service, and chat responses use OpenRouter's free models.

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

Edit `.env` and set `OPENROUTER_API_KEY`. The key stays in the ignored `.env`
file; do not put it in source code.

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
| `OPENROUTER_MODELS` | `openrouter/free,google/gemma-4-26b-a4b-it:free` | Comma-separated primary and fallback free models. |
| `SUNDAY_MEMORY_TURNS` | `6` | Number of recent user/assistant turns sent to the model. |
| `SUNDAY_TURN_TIME_BUDGET_SECONDS` | `12` | Maximum time allowed for tool classification and the chat response after speech is recognized. |
| `SUNDAY_MODEL_REQUEST_TIMEOUT_SECONDS` | `5` | Per-request timeout for chat model calls. |
| `SUNDAY_TOOL_CLASSIFIER_TIMEOUT_SECONDS` | `2.5` | Short timeout for model-based tool classification. |
| `SUNDAY_MODEL_RETRY_DELAY_SECONDS` | `0.25` | Delay between retries for a chat model. |
| `SUNDAY_PIPER_VOICE` | `en_US-lessac-medium` | Piper voice name downloaded into the voice directory. |
| `SUNDAY_PIPER_DATA_DIR` | `voices` beside `assistant1.py` | Directory containing Piper voice files. |
| `SUNDAY_WAKE_WORD_THRESHOLD` | `0.5` | openWakeWord detection threshold; tune for the microphone and room. |
| `SUNDAY_CONTACT_EMAIL` | *(unset)* | Optional contact included in the Nominatim User-Agent. |

OpenRouter's free-model availability and rate limits vary by model and account,
and providers may retire model IDs. Sunday retries transient failures with
backoff and tries the next configured model after a model error or rate limit.
If both configured models are unavailable, update `OPENROUTER_MODELS` to IDs
currently listed as free by OpenRouter. Free service is not guaranteed to be
uninterrupted.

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
free-model availability, and installed voice. Automated tests use mocked HTTP
responses; real microphone, speaker, Windows GUI, and live OpenRouter latency
must be checked on the target PC.

## Notes

- The openWakeWord model is included with its Python package. Download the
  Piper voice once; both are used locally after setup.
- A microphone is required for voice mode. `SpeechRecognition` uses PyAudio
  for command capture.
- `assistant1.py` is the assistant launched by the existing GUI. The alternate
  `assistant.py` is not part of this setup.

## Tools

Tools are separate Python modules registered by `JarvisAI/tools/`. Sunday uses
the configured OpenRouter model to return a strict JSON intent for a registered
tool; unknown tools, invalid JSON, and invalid parameters are rejected. Only
the user's direct utterance is used for intent selection. Text obtained from
email or web pages is treated as untrusted content and is never routed back
through tool selection.

The registered tools cover local time/date, web search, desktop apps and
windows, volume, screenshots, shutdown, and restart. Chrome is the only
allowlisted desktop app until the allowlist is explicitly expanded in
`tools/apps.py`. Window closing, shutdown, and restart require the user to say
exactly "yes" aloud after Sunday asks for confirmation; typing confirmation in
text mode is not accepted. Screenshots are saved locally in the ignored
`screenshots/` directory. App control requires Windows and the configured
packages in `requirements.txt`.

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
12,000 characters of plain-text body to the configured OpenRouter model. The
summary request has no tool definitions and marks the email as untrusted
content. Email bodies are not used in tool-intent classification. Consider
this data-sharing behavior before enabling email summaries.
