"""Section 1 skills for guest Wi-Fi sharing, per-person profiles, and privacy mic cut."""

import json
import os
import re
from typing import Any

from sunday.plugins import PluginContext, PluginResult, skill


def _load_profiles(ctx: PluginContext) -> dict[str, str]:
    path = ctx.storage_path("profiles_registry.json")
    if not path.is_file():
        return {"default": "Default"}
    return json.loads(path.read_text(encoding="utf-8"))


def _save_profiles(ctx: PluginContext, profiles: dict[str, str]) -> None:
    path = ctx.storage_path("profiles_registry.json")
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(profiles, indent=2), encoding="utf-8")
    os.replace(tmp, path)


@skill(
    ability_id="0098",
    name="guest_wifi_helper",
    description="Shares the Wi-Fi password with guests safely.",
    triggers=["share guest wifi"],
    parameters={
        "type": "object",
        "properties": {
            "action": {"type": "string", "enum": ["set", "share"]},
            "ssid": {"type": "string", "minLength": 1, "maxLength": 64},
            "password": {"type": "string", "minLength": 0, "maxLength": 128},
        },
        "required": ["action"],
        "additionalProperties": False,
    },
    permissions=["files"],
)
def guest_wifi_helper(params: dict[str, Any], ctx: PluginContext) -> PluginResult:
    action = params["action"]
    path = ctx.storage_path("guest_wifi.json")
    if action == "set":
        ssid = params.get("ssid", "").strip()
        if not ssid:
            return PluginResult(False, "Please provide the guest Wi-Fi network name.", "Missing SSID.")
        payload = {"ssid": ssid, "password": params.get("password", "")}
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(".tmp")
        tmp.write_text(json.dumps(payload), encoding="utf-8")
        os.replace(tmp, path)
        return PluginResult(True, f"Saved guest Wi-Fi network '{ssid}'.", f"Guest SSID saved: {ssid}.")
    if not path.is_file():
        return PluginResult(False, "No guest Wi-Fi credentials are configured yet.", "Not configured.")
    data = json.loads(path.read_text(encoding="utf-8"))
    ssid = data.get("ssid", "")
    pw = data.get("password", "")
    qr_payload = f"WIFI:T:WPA;S:{ssid};P:{pw};;"
    display = f"Guest Wi-Fi\nNetwork: {ssid}\nPassword: {pw or '(open)'}\nQR: {qr_payload}"
    # Never speak the password aloud; display it safely on screen.
    return PluginResult(True, f"Guest Wi-Fi details for {ssid} are shown on screen.", display, {"ssid": ssid, "qr": qr_payload})


@skill(
    ability_id="0099",
    name="voice_profile_manager",
    description="Gives each family member a personal profile.",
    triggers=["who is the current profile"],
    parameters={
        "type": "object",
        "properties": {
            "action": {"type": "string", "enum": ["create", "switch", "list", "current"]},
            "profile_name": {"type": "string", "minLength": 1, "maxLength": 64},
        },
        "required": ["action"],
        "additionalProperties": False,
    },
    permissions=["files"],
)
def voice_profile_manager(params: dict[str, Any], ctx: PluginContext) -> PluginResult:
    action = params["action"]
    profiles = _load_profiles(ctx)
    if action == "list":
        names = [f"{label} ({pid})" for pid, label in sorted(profiles.items())]
        return PluginResult(True, f"Profiles: {', '.join(names)}.", ", ".join(names), {"profiles": profiles})
    if action == "current":
        pid = ctx.get_active_profile()
        label = profiles.get(pid, pid)
        return PluginResult(True, f"Active profile is {label}.", label, {"profile_id": pid, "label": label})
    raw_name = params.get("profile_name", "").strip()
    if not raw_name:
        return PluginResult(False, "Please provide a profile name.", "Missing profile_name.")
    pid = re.sub(r"[^a-z0-9_-]", "_", raw_name.lower())
    if not pid:
        return PluginResult(False, "Invalid profile name.", "Invalid profile_name.")
    if action == "create":
        profiles[pid] = raw_name
        _save_profiles(ctx, profiles)
        return PluginResult(True, f"Created profile '{raw_name}'.", f"Created {raw_name}.", {"profile_id": pid})
    if pid not in profiles:
        profiles[pid] = raw_name
        _save_profiles(ctx, profiles)
    active = ctx.switch_active_profile(pid)
    return PluginResult(True, f"Switched to profile '{profiles.get(active, active)}'.", f"Profile: {active}.", {"profile_id": active})


@skill(
    ability_id="0100",
    name="privacy_switch",
    description="Stops listening completely on command.",
    triggers=["stop listening", "turn on privacy switch"],
    parameters={
        "type": "object",
        "properties": {"action": {"type": "string", "enum": ["stop", "status", "resume"]}},
        "required": [],
        "additionalProperties": False,
    },
    permissions=["mic"],
)
def privacy_switch(params: dict[str, Any], ctx: PluginContext) -> PluginResult:
    action = params.get("action", "stop")
    if action == "status":
        muted = ctx.is_mic_muted()
        speech = "Privacy switch is ON: microphone capture is stopped." if muted else "Microphone capture is active."
        return PluginResult(True, speech, speech, {"mic_muted": muted})
    if action == "resume":
        ok = ctx.resume_listening()
        speech = "Microphone listening resumed." if ok else "Microphone control is unavailable in this context."
        return PluginResult(ok, speech, speech, {"mic_muted": ctx.is_mic_muted()})
    ok = ctx.stop_listening()
    speech = "Privacy switch enabled. Microphone capture is completely stopped." if ok else "Privacy switch could not stop the microphone in this context."
    return PluginResult(ok, speech, speech, {"mic_muted": ctx.is_mic_muted()})
