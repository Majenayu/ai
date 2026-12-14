"""Pure helpers for translating backend events into GUI state and messages."""

from datetime import datetime


STATUS_LABELS = {
    "idle": "Ready",
    "listening": "Listening",
    "recognizing": "Recognizing",
    "thinking": "Thinking",
    "processing": "Thinking",
    "speaking": "Speaking",
    "confirmation": "Confirm by voice",
    "error": "Error",
    "offline": "Offline",
    "clear_history": "Ready",
}

FALLBACK_REPLY = "Sorry, I didn't get a reply. Please try again."


def event_message(event):
    """Return one timestamped conversation message from a backend event."""
    timestamp = event.get("timestamp")
    try:
        time_text = datetime.fromtimestamp(float(timestamp)).strftime("%H:%M:%S")
    except (TypeError, ValueError, OSError):
        try:
            time_text = datetime.strptime(
                str(timestamp), "%H:%M:%S"
            ).strftime("%H:%M:%S")
        except (TypeError, ValueError):
            time_text = datetime.now().strftime("%H:%M:%S")

    text = event.get("user_command")
    if isinstance(text, str) and text.strip():
        return {"role": "user", "text": text.strip(), "timestamp": time_text}

    text = event.get("ai_response")
    if not isinstance(text, str) or not text.strip():
        return None
    warning = event.get("action") == "error" or event.get("error") or text.strip() == FALLBACK_REPLY
    return {
        "role": "warning" if warning else "assistant",
        "text": text.strip(),
        "timestamp": time_text,
    }


def reduce_status(state, event):
    """Apply one backend event without inferring activity from animations."""
    state = dict(state)
    action = event.get("action", "unknown")
    state["action"] = action
    state["label"] = STATUS_LABELS.get(action, action.capitalize())
    for key in ("provider", "model", "response_ms", "mic_muted", "mic_level", "self_test"):
        if key in event and event[key] is not None:
            state[key] = event[key]
    if "mic_level" in event and event["mic_level"] is None:
        state["mic_level"] = 0.0
    if "confirmation" in event:
        state["confirmation"] = event["confirmation"]
    if action == "error":
        state["error"] = event.get("error") or event.get("ai_response") or "Assistant error"
    elif action == "offline":
        state["error"] = state.get("error")
    return state
