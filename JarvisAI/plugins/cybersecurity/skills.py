"""Cybersecurity plugin (agent Aegis): list.txt abilities 0501-0600.

Defensive only, trust-by-design. Every tool either (a) performs a real
local/read-only check, (b) returns a structured guide, or (c) returns an
honest needs-setup result. Risky actions are risk="confirm"/"dangerous",
so the registry approval gate runs before these handlers; dangerous
actions additionally require HUD approval (voice "yes" never suffices).
No offensive capability: no exploitation, fuzzing, credential attacks,
or scanning of systems the user does not own. See docs/CYBERSECURITY.md
for the per-ID coverage table (real / guide / needs-setup).
"""
import hashlib
import ipaddress
import json
import os
import platform
import re
import secrets
import shutil
import socket
import ssl
import string
import subprocess
import sys
import time
import urllib.parse
import urllib.request
import zipfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from sunday.plugins import PluginContext, PluginResult, skill

_CREDENTIAL_NAMES = (
    ".env", "id_rsa", "id_ed25519", "credentials", "token.json",
    "login data", "cookies", "key4.db", "logins.json",
)
_CREDENTIAL_SUFFIXES = (".kdbx", ".pem", ".key", ".ppk")


def _ok(speech: str, display: str | None = None,
        data: dict[str, Any] | None = None) -> PluginResult:
    return PluginResult(True, speech, display if display is not None else speech,
                        data or {})


def _fail(msg: str) -> PluginResult:
    return PluginResult(False, msg, msg, {})


def _guide(title: str, steps: list[str],
           data: dict[str, Any] | None = None) -> PluginResult:
    display = title + "\n" + "\n".join(
        f"{i}. {step}" for i, step in enumerate(steps, 1))
    payload = {"guide": title, "steps": steps}
    payload.update(data or {})
    return PluginResult(True, f"{title}. I have put the steps on screen.",
                        display, payload)


def _needs_setup(what: str, steps: list[str]) -> PluginResult:
    display = f"Needs setup: {what}\n" + "\n".join(
        f"{i}. {step}" for i, step in enumerate(steps, 1))
    return PluginResult(
        False, f"That needs setup first: {what}. Steps are on screen.",
        display, {"needs_setup": True, "what": what, "steps": steps})


def _is_windows() -> bool:
    return sys.platform.startswith("win")


def _run_allowlisted(argv: list[str], timeout: int = 15) -> tuple[int, str]:
    """Run a fixed, allowlisted command. shell=False always."""
    try:
        proc = subprocess.run(argv, capture_output=True, text=True,
                              timeout=timeout, shell=False)
        out = (proc.stdout or "") + (proc.stderr or "")
        return proc.returncode, out[:20000]
    except (OSError, subprocess.TimeoutExpired) as error:
        return -1, str(error)


def _storage(ctx: PluginContext) -> Path:
    try:
        path = Path(ctx.profile_storage_path("cybersecurity"))
        path = path.parent if path.suffix else path
    except Exception:
        path = Path.home() / ".sunday" / "cybersecurity"
    path.mkdir(parents=True, exist_ok=True)
    return path


def _scope_roots() -> list[Path]:
    raw = os.environ.get("SUNDAY_COMPUTER_ROOTS", "").strip()
    if raw:
        return [Path(p) for p in raw.split(os.pathsep) if p.strip()]
    home = Path.home()
    roots = [home / name for name in ("Documents", "Desktop")
             if (home / name).is_dir()]
    return roots or [home]


def _scoped_path(ctx: PluginContext, raw: str) -> Path | None:
    """Resolve raw inside allowed roots; deny credential files. None=denied."""
    if not raw or "\x00" in raw:
        return None
    name = Path(raw).name.lower()
    if any(token in name for token in _CREDENTIAL_NAMES):
        return None
    if name.endswith(_CREDENTIAL_SUFFIXES):
        return None
    for root in _scope_roots():
        candidate = Path(raw)
        if not candidate.is_absolute():
            candidate = root / raw
        try:
            resolved = candidate.resolve()
            resolved.relative_to(root.resolve())
        except (OSError, ValueError):
            continue
        return resolved
    return None


def _check_public_url(url: str) -> str | None:
    """SSRF guard: return error string, or None if the URL is public https."""
    try:
        parsed = urllib.parse.urlparse(url)
    except ValueError:
        return "That URL could not be parsed."
    if parsed.scheme != "https":
        return "Only https URLs are checked."
    host = (parsed.hostname or "").lower()
    if not host:
        return "That URL has no host."
    if host in ("localhost", "metadata", "metadata.google.internal") \
            or host.endswith((".localhost", ".local", ".internal")):
        return "Local/internal hosts are blocked."
    try:
        infos = socket.getaddrinfo(host, 443, proto=socket.IPPROTO_TCP)
    except OSError:
        return "That host could not be resolved."
    for info in infos:
        try:
            addr = ipaddress.ip_address(info[4][0])
        except ValueError:
            return "That host resolved to an invalid address."
        if (addr.is_private or addr.is_loopback or addr.is_link_local
                or addr.is_multicast or addr.is_reserved
                or addr.is_unspecified):
            return "That host resolves to a non-public address; blocked."
    return None


def _https_get_json(url: str,
                    headers: dict[str, str] | None = None) -> dict | None:
    error = _check_public_url(url)
    if error:
        return None
    request = urllib.request.Request(
        url, headers={"User-Agent": "Sunday-Cybersecurity/1.0",
                      **(headers or {})})
    try:
        with urllib.request.urlopen(request, timeout=8) as response:
            raw = response.read(500_000)
        data = json.loads(raw.decode("utf-8", "replace"))
        return data if isinstance(data, dict) else None
    except (OSError, ValueError):
        return None


def _redact(text: str) -> str:
    text = re.sub(r"(sk-|ghp_|AKIA|xox[baprs]-)[A-Za-z0-9_\-]{8,}",
                  r"\1[redacted]", text)
    text = re.sub(r"(?i)(password|passwd|secret|token)\s*[:=]\s*\S+",
                  r"\1=[redacted]", text)
    return text

"""Sunday cybersecurity plugin, Part A (fragment for skills.py).

Defensive, own-device checks and guides only. Covers ability IDs
501, 502, 503, 504, 505, 506, 507, 509, 510, 511, 512, 532, 533,
534, 535, 536, 537, 538, 540, 541, 571, 572, 575, 576, 577, 582,
586 and 600. No offensive capability, no credential handling: these
tools never ask for, log or echo passwords. Assumes the host module
already provides the standard names and helpers listed in the spec.
"""

# ---------------------------------------------------------------------
# Private helpers (prefixed to avoid collisions when concatenated)
# ---------------------------------------------------------------------

_PA_RISKY_PORTS = {
    21: "FTP sends files and passwords unencrypted; prefer SFTP/FTPS or turn it off.",
    23: "Telnet is unencrypted remote access; disable it and use SSH instead.",
    135: "Windows RPC endpoint mapper; should not be reachable from untrusted networks.",
    139: "Legacy NetBIOS file sharing; disable if you do not need old-style sharing.",
    445: "SMB file sharing; a frequent ransomware entry point if exposed beyond your LAN.",
    3389: "Remote Desktop (RDP); brute-force target if exposed - keep it LAN/VPN only, with MFA.",
    5900: "VNC remote desktop; often weakly authenticated - keep it LAN/VPN only or disable.",
}

_PA_SUSPICIOUS_MARKERS = (
    "\\temp\\", "/tmp/", "\\appdata\\", "/appdata/", "\\downloads\\",
    "/downloads/", "powershell -enc", "powershell.exe -enc", "-encodedcommand",
    "wscript", "cscript", "mshta", "rundll32", "cmd /c", "cmd.exe /c",
    "certutil -urlcache", "bitsadmin", "regsvr32 /s /n /u /i:http",
)


def _pa_params(params):
    """Return params as a dict, whatever the caller handed us."""
    return params if isinstance(params, dict) else {}


def _pa_clip(text, limit=4000):
    text = "" if text is None else str(text)
    if len(text) > limit:
        return text[:limit] + "\n... (truncated)"
    return text


def _pa_redact(text):
    """Strip token/password-looking values before anything is shown."""
    text = "" if text is None else str(text)
    text = re.sub(r"(?i)(bearer\s+)[A-Za-z0-9._\-]{8,}", r"\1[redacted]", text)
    text = re.sub(
        r"(?i)\b(password|passwd|pwd|token|api[_-]?key|secret|authorization)"
        r"(\s*[:=]\s*)\S+",
        r"\1\2[redacted]",
        text,
    )
    text = re.sub(r"\b[A-Fa-f0-9]{40,}\b", "[redacted-long-hex]", text)
    text = re.sub(r"\b[A-Za-z0-9+/=_-]{48,}\b", "[redacted-long-token]", text)
    return text


def _pa_run(argv, timeout=15):
    """Run a fixed argv through the allowlist helper; never raise.

    Returns (returncode, output_text). Any failure yields (None, reason).
    """
    try:
        result = _run_allowlisted(list(argv), timeout=timeout)
    except Exception as exc:  # helper missing/blocked/timeout
        return None, "command unavailable: " + exc.__class__.__name__
    try:
        rc, out = result
    except Exception:
        return None, "command returned an unexpected result"
    if isinstance(out, bytes):
        out = out.decode("utf-8", "replace")
    return rc, _pa_redact(_pa_clip(out, 8000))


def _pa_powershell(script, timeout=20):
    """Run one fixed, hard-coded PowerShell snippet (Windows only)."""
    return _pa_run(
        ["powershell", "-NoProfile", "-NonInteractive", "-Command", script],
        timeout=timeout,
    )


def _pa_suspicious_reasons(text):
    lowered = str(text).lower()
    return [m.strip() for m in _PA_SUSPICIOUS_MARKERS if m in lowered]


def _pa_gateway_and_dns():
    """Best-effort default gateway + DNS servers. Returns (gateway, [dns])."""
    gateway = None
    dns = []
    try:
        if _is_windows():
            rc, out = _pa_run(["ipconfig", "/all"], timeout=15)
            if rc == 0:
                for line in out.splitlines():
                    low = line.lower()
                    ips = re.findall(r"\b\d{1,3}(?:\.\d{1,3}){3}\b", line)
                    if not ips:
                        continue
                    if "default gateway" in low and gateway is None:
                        gateway = ips[0]
                    elif "dns servers" in low:
                        dns.extend(ips)
                    elif dns and line[:1].isspace() and ":" not in line:
                        dns.extend(ips)
        else:
            resolv = Path("/etc/resolv.conf")
            if resolv.is_file():
                for line in resolv.read_text(errors="replace").splitlines()[:50]:
                    parts = line.split()
                    if len(parts) >= 2 and parts[0] == "nameserver":
                        dns.append(parts[1])
            route = Path("/proc/net/route")
            if route.is_file():
                for line in route.read_text(errors="replace").splitlines()[1:]:
                    fields = line.split()
                    if len(fields) >= 3 and fields[1] == "00000000":
                        raw = fields[2]
                        if len(raw) == 8:
                            gateway = ".".join(
                                str(int(raw[i:i + 2], 16)) for i in (6, 4, 2, 0)
                            )
                        break
    except Exception:
        pass
    seen = []
    for server in dns:
        if server not in seen:
            seen.append(server)
    return gateway, seen[:6]


def _pa_lines(title, rows):
    return title + "\n" + "\n".join("- " + str(r) for r in rows)


# ---------------------------------------------------------------------
# 1. security_posture_check -- IDs 501, 571, 572
# ---------------------------------------------------------------------

@skill(
    ability_id="0501",
    name="security_posture_check",
    description=(
        "Defensive check of your own PC: firewall, antivirus, disk "
        "encryption and platform basics, with a 0-100 security score "
        "and a fix-it checklist (IDs 501, 571, 572)."
    ),
    triggers=[
        "check my security", "security score", "security checklist",
        "how secure is my pc", "test my pc for weak spots",
    ],
    parameters={"type": "object", "properties": {}, "additionalProperties": False},
    permissions=["system"],
    risk="safe",
    idempotent=True,
)
def security_posture_check(params, ctx):
    """IDs 501 (weak-spot test), 571 (monthly checklist), 572 (score)."""
    try:
        checks = []

        def add(name, status, detail, points):
            # status: pass / fail / unknown; points = weight when known
            checks.append({
                "name": name, "status": status,
                "detail": _pa_clip(detail, 300), "weight": points,
            })

        system = platform.system() or "unknown"
        release = platform.release() or ""
        add("Operating system", "pass" if system else "unknown",
            (system + " " + release).strip() or "could not detect", 10)

        version = sys.version_info
        py_ok = (version[0], version[1]) >= (3, 10)
        add("Python runtime", "pass" if py_ok else "fail",
            "Python %d.%d.%d%s" % (
                version[0], version[1], version[2],
                "" if py_ok else " - old; upgrade to a supported release",
            ), 10)

        if _is_windows():
            rc, out = _pa_run(
                ["netsh", "advfirewall", "show", "allprofiles", "state"])
            if rc == 0 and out.strip():
                states = re.findall(r"(?i)state\s+(ON|OFF)", out)
                if states and all(s.upper() == "ON" for s in states):
                    add("Windows Firewall", "pass", "all profiles ON", 25)
                elif states:
                    add("Windows Firewall", "fail",
                        "some profile is OFF: " + ", ".join(states), 25)
                else:
                    add("Windows Firewall", "unknown", _pa_clip(out, 200), 25)
            else:
                add("Windows Firewall", "unknown",
                    "could not read firewall state (may need admin)", 25)

            rc, out = _pa_powershell(
                "Get-MpComputerStatus | Select-Object -Property "
                "AntivirusEnabled,RealTimeProtectionEnabled,"
                "AntivirusSignatureLastUpdated | Format-List")
            if rc == 0 and "True" in out:
                realtime = bool(re.search(
                    r"RealTimeProtectionEnabled\s*:\s*True", out))
                add("Microsoft Defender", "pass" if realtime else "fail",
                    "real-time protection " + ("on" if realtime else "OFF"),
                    25)
            elif rc == 0 and out.strip():
                add("Microsoft Defender", "fail",
                    "Defender reports protection off or another AV is in "
                    "charge - verify in Windows Security", 25)
            else:
                add("Microsoft Defender", "unknown",
                    "could not query Defender status", 25)

            rc, out = _pa_run(["manage-bde", "-status", "C:"])
            if rc == 0 and re.search(r"(?i)protection\s+on", out):
                add("BitLocker (C:)", "pass", "protection on", 20)
            elif rc == 0 and re.search(r"(?i)protection\s+off", out):
                add("BitLocker (C:)", "fail",
                    "disk encryption off - enable BitLocker and save the "
                    "recovery key somewhere safe offline", 20)
            else:
                add("BitLocker (C:)", "unknown",
                    "could not read BitLocker state (may need admin or "
                    "this edition lacks BitLocker)", 20)
        elif system == "Linux":
            rc, out = _pa_run(["ufw", "status"])
            if rc == 0 and "active" in out.lower():
                add("Firewall (ufw)", "pass", "ufw active", 25)
            elif rc == 0 and out.strip():
                add("Firewall (ufw)", "fail", _pa_clip(out.splitlines()[0], 120), 25)
            else:
                add("Firewall (ufw)", "unknown",
                    "ufw not readable here; check your distro firewall", 25)
            add("Antivirus", "unknown",
                "no single Linux AV to query; keep packages patched and "
                "only install from trusted repos", 25)
            add("Disk encryption", "unknown",
                "check LUKS with: lsblk -f (look for crypto_LUKS)", 20)
        else:
            add("Firewall", "unknown",
                "open your OS security settings to confirm the firewall "
                "is on", 25)
            add("Antivirus", "unknown",
                "confirm built-in protection is on in OS settings", 25)
            add("Disk encryption", "unknown",
                "confirm FileVault / device encryption is on", 20)

        gateway, dns = _pa_gateway_and_dns()
        add("Network basics", "pass" if (gateway or dns) else "unknown",
            "gateway %s, DNS %s" % (gateway or "unknown",
                                    ", ".join(dns) or "unknown"), 10)

        known = [c for c in checks if c["status"] in ("pass", "fail")]
        earned = sum(c["weight"] for c in known if c["status"] == "pass")
        possible = sum(c["weight"] for c in known)
        score = int(round(100.0 * earned / possible)) if possible else 0
        coverage = "%d of %d checks could be verified" % (len(known), len(checks))

        rows = []
        for c in checks:
            mark = {"pass": "OK", "fail": "FIX", "unknown": "?"}[c["status"]]
            rows.append("[%s] %s: %s" % (mark, c["name"], c["detail"]))
        todo = [c["name"] + ": " + c["detail"] for c in checks
                if c["status"] != "pass"]
        todo += [
            "Turn on automatic OS and browser updates; restart weekly.",
            "Use unique passwords in a password manager + two-factor login.",
            "Keep an offline/cloud backup and test restoring one file.",
            "Re-run this checklist monthly (ID 571).",
        ]
        speech = (
            "Your security score is %d out of 100, based on the checks I "
            "could verify (%s). %s" % (
                score, coverage,
                "Everything verified looks good." if earned == possible
                else "See the checklist for what to fix first.",
            )
        )
        display = _pa_lines(
            "Security score: %d/100 (%s)" % (score, coverage), rows)
        display += "\n\nChecklist:\n" + "\n".join("- " + t for t in todo)
        return _ok(speech, display=display, data={
            "score": score, "coverage": coverage, "checks": checks,
            "checklist": todo, "ids": [501, 571, 572],
        })
    except Exception:
        return _fail("I could not finish the security posture check. "
                     "Nothing was changed; try again or check Windows "
                     "Security / your OS security settings manually.")


# ---------------------------------------------------------------------
# 2. network_devices -- IDs 502, 503
# ---------------------------------------------------------------------

@skill(
    ability_id="0502",
    name="network_devices",
    description=(
        "List devices your PC has recently seen on your home network "
        "(from the ARP cache) and warn about devices not in your saved "
        "baseline (IDs 502, 503). Read-only; no active scanning."
    ),
    triggers=[
        "what devices are on my network", "unknown device on my wifi",
        "list network devices", "who is on my wifi",
    ],
    parameters={
        "type": "object",
        "properties": {
            "update_baseline": {
                "type": "boolean",
                "description": "Save the current device list as the trusted baseline.",
            },
        },
        "additionalProperties": False,
    },
    permissions=["network", "system"],
    risk="safe",
    idempotent=True,
)
def network_devices(params, ctx):
    """IDs 502 (device list), 503 (unknown-device alerter)."""
    try:
        update = bool(_pa_params(params).get("update_baseline", False))
        devices = {}

        def note(ip, mac):
            mac = mac.lower().replace("-", ":")
            if mac in ("ff:ff:ff:ff:ff:ff", "00:00:00:00:00:00"):
                return
            if ip.endswith(".255") or ip.startswith("224."):
                return
            devices[mac] = {"ip": ip, "mac": mac}

        rc, out = _pa_run(["arp", "-a"], timeout=15)
        if rc == 0 and out.strip():
            for ip, mac in re.findall(
                    r"(\d{1,3}(?:\.\d{1,3}){3})\s+"
                    r"([0-9a-fA-F]{2}(?:[-:][0-9a-fA-F]{2}){5})", out):
                note(ip, mac)
        if not devices and not _is_windows():
            arp_file = Path("/proc/net/arp")
            if arp_file.is_file():
                for line in arp_file.read_text(errors="replace").splitlines()[1:]:
                    fields = line.split()
                    if len(fields) >= 4:
                        note(fields[0], fields[3])

        if not devices:
            return _guide(
                "No network neighbours visible yet",
                [
                    "Your PC only lists devices it has talked to recently "
                    "(ARP cache), so an empty list does not prove the "
                    "network is empty.",
                    "Use the router's admin page / app for the full "
                    "connected-devices list - that is the authoritative view.",
                    "Browse a little, then ask me again; phones and TVs "
                    "usually appear once they exchange traffic.",
                ],
                data={"devices": [], "ids": [502, 503]},
            )

        baseline = {}
        baseline_path = None
        try:
            baseline_path = Path(_storage(ctx)) / "network_baseline.json"
            if baseline_path.is_file():
                saved = json.loads(baseline_path.read_text(errors="replace"))
                if isinstance(saved, dict):
                    baseline = saved
        except Exception:
            baseline = {}

        current = sorted(devices.values(), key=lambda d: d["ip"])
        first_run = not baseline
        new_devices = [d for d in current if d["mac"] not in baseline]
        gone = [mac for mac in baseline if mac not in devices]

        saved_now = False
        if (first_run or update) and baseline_path is not None:
            try:
                merged = dict(baseline)
                for d in current:
                    merged[d["mac"]] = d["ip"]
                baseline_path.write_text(json.dumps(merged, indent=2))
                saved_now = True
            except Exception:
                saved_now = False

        rows = ["%s  %s%s" % (
            d["ip"], d["mac"],
            "  <- NEW since baseline" if (d in new_devices and not first_run)
            else "") for d in current[:64]]
        if first_run:
            speech = ("I found %d device(s) your PC has seen recently and "
                      "saved them as your baseline. Next time I can warn "
                      "you about newcomers." % len(current))
        elif new_devices:
            speech = ("Warning: %d device(s) are not in your baseline: %s. "
                      "If you do not recognise them, check your router's "
                      "device list and consider changing the Wi-Fi password."
                      % (len(new_devices),
                         ", ".join(d["ip"] for d in new_devices[:5])))
        else:
            speech = ("I see %d device(s), all already in your baseline. "
                      "No unknown newcomers." % len(current))
        if update and saved_now:
            speech += " Baseline updated."
        display = _pa_lines(
            "Devices recently seen by this PC (%d):" % len(current), rows)
        display += ("\nNote: this is the ARP cache, not a full scan - "
                    "sleeping devices may be missing. Your router's "
                    "connected-devices page is the complete list.")
        if gone:
            display += "\nBaseline devices not seen now: %d" % len(gone)
        return _ok(speech, display=display, data={
            "devices": current, "new_devices": [] if first_run else new_devices,
            "baseline_saved": saved_now, "ids": [502, 503],
        })
    except Exception:
        return _fail("I could not read the network device list. Nothing "
                     "was changed; your router's device page will show "
                     "the full list.")


# ---------------------------------------------------------------------
# 3. router_wifi_guide -- IDs 504, 537, 575, 576, 577, 600
# ---------------------------------------------------------------------

_PA_WIFI_GUIDES = {
    "router": [
        "Open your router admin page (gateway address below) and sign in "
        "with the admin account - if it still uses the factory default "
        "password printed in the manual, change it now to a unique one "
        "stored in your password manager. Never tell me the password.",
        "Update router firmware from the vendor's own update button; "
        "reboot afterwards.",
        "Use WPA3 if offered, otherwise WPA2-AES. Disable WPS and "
        "remote/WAN administration.",
        "Turn off UPnP unless something at home truly needs it.",
        "Review the connected-devices list; remove anything unknown, "
        "then change the Wi-Fi password if you found a stranger.",
    ],
    "public_wifi": [
        "Prefer your phone's mobile data for banking and email.",
        "If you must use public Wi-Fi, confirm the exact network name "
        "with staff - attackers run lookalike hotspots.",
        "Turn on your VPN before opening sensitive apps, and keep the "
        "firewall on with the network set to Public.",
        "Avoid entering passwords on sites without HTTPS, and log out "
        "when done. Forget the network afterwards.",
        "Never accept a pop-up asking you to install a profile or "
        "certificate to 'get faster Wi-Fi'.",
    ],
    "smart_home": [
        "Put smart bulbs/plugs/TVs on the guest network or a separate "
        "IoT SSID so a hacked gadget cannot reach your PC.",
        "Change every default device password; enable auto-updates in "
        "each vendor app.",
        "Disable features you do not use (remote access, voice "
        "purchasing, UPnP) and review which accounts are linked.",
        "Replace devices that no longer receive security updates, "
        "especially cameras and door locks.",
    ],
    "camera": [
        "Change the camera/NVR default password and enable two-factor "
        "login in the vendor app.",
        "Never port-forward a camera to the internet; use the vendor "
        "app or a VPN to view it remotely.",
        "Update camera firmware, disable UPnP and any 'P2P/cloud' mode "
        "you do not need.",
        "Check the app's shared-users list and remove people who no "
        "longer need access.",
        "Point indoor cameras away from private areas and use privacy "
        "mode/shutter when home.",
    ],
    "guest_network": [
        "In the router app, enable the Guest network with its own "
        "password, different from your main Wi-Fi password.",
        "Turn on client/AP isolation so guests cannot see your PC, "
        "printer or NAS.",
        "Set a bandwidth limit and, if offered, a schedule so it is "
        "off when nobody is visiting.",
        "Share the guest password freely; rotate it after big gatherings. "
        "Keep your main password private.",
    ],
    "wifi_password": [
        "Pick a long passphrase (4+ random words or 16+ characters); "
        "store it in your password manager. Do not say it to me.",
        "Router app -> Wi-Fi settings -> change the password for both "
        "2.4 GHz and 5 GHz bands, keeping WPA3/WPA2-AES.",
        "Expect every device to disconnect; reconnect phones/PCs first, "
        "then TVs and smart gadgets.",
        "Also change the router admin password if it is still the "
        "factory default - that is a different password.",
        "Update any printed QR code you keep for guests, and destroy "
        "the old one.",
    ],
}


@skill(
    ability_id="0504",
    name="router_wifi_guide",
    description=(
        "Step-by-step defensive guides for your router, public Wi-Fi, "
        "smart home, cameras, guest network and changing your Wi-Fi "
        "password, plus your detected gateway/DNS (IDs 504, 537, 575, "
        "576, 577, 600). Never asks for any password."
    ),
    triggers=[
        "secure my router", "public wifi safety", "smart home security",
        "protect my camera", "set up guest network",
        "change wifi password",
    ],
    parameters={
        "type": "object",
        "properties": {
            "topic": {
                "type": "string",
                "enum": ["router", "public_wifi", "smart_home", "camera",
                         "guest_network", "wifi_password"],
            },
        },
        "additionalProperties": False,
    },
    permissions=["network"],
    risk="safe",
    idempotent=True,
)
def router_wifi_guide(params, ctx):
    """IDs 504, 537, 575, 576, 577, 600 (guide topics)."""
    try:
        topic = _pa_params(params).get("topic", "router")
        if topic not in _PA_WIFI_GUIDES:
            return _fail("Pick a topic: router, public_wifi, smart_home, "
                         "camera, guest_network or wifi_password.")
        gateway, dns = _pa_gateway_and_dns()
        steps = list(_PA_WIFI_GUIDES[topic])
        if gateway:
            steps.insert(0, "Your router (default gateway) appears to be "
                            "at https://%s or http://%s - only sign in on "
                            "your own home network." % (gateway, gateway))
        else:
            steps.insert(0, "I could not detect your gateway; it is "
                            "usually printed on the router label "
                            "(often 192.168.1.1 or 192.168.0.1).")
        if dns:
            steps.append("DNS servers in use: " + ", ".join(dns) +
                         ". If you do not recognise them and did not set "
                         "them, check the router's DNS settings.")
        titles = {
            "router": "Router hardening", "public_wifi": "Public Wi-Fi safety",
            "smart_home": "Smart-home security", "camera": "Camera protection",
            "guest_network": "Guest network setup",
            "wifi_password": "Changing your Wi-Fi password",
        }
        return _guide(titles[topic], steps, data={
            "topic": topic, "gateway": gateway, "dns": dns,
            "ids": [504, 537, 575, 576, 577, 600],
        })
    except Exception:
        return _fail("I could not build that guide. Nothing was changed.")


# ---------------------------------------------------------------------
# 4. open_ports_check -- ID 505
# ---------------------------------------------------------------------

@skill(
    ability_id="0505",
    name="open_ports_check",
    description=(
        "List ports your own PC is listening on and explain risky ones "
        "(FTP, Telnet, SMB, RDP, VNC...) (ID 505). Local read-only check."
    ),
    triggers=[
        "check open ports", "what ports are open", "listening ports",
        "is rdp exposed",
    ],
    parameters={"type": "object", "properties": {}, "additionalProperties": False},
    permissions=["system", "network"],
    risk="safe",
    idempotent=True,
)
def open_ports_check(params, ctx):
    """ID 505 (open-port checker, own PC only)."""
    try:
        listeners = {}

        def note(address, port, pid):
            try:
                port = int(port)
            except Exception:
                return
            if not 1 <= port <= 65535:
                return
            key = (address, port)
            listeners[key] = {
                "address": address, "port": port, "pid": pid or None,
                "localhost_only": address in ("127.0.0.1", "::1", "localhost"),
                "risk": _PA_RISKY_PORTS.get(port),
            }

        if _is_windows():
            rc, out = _pa_run(["netstat", "-ano"], timeout=20)
            if rc == 0:
                for line in out.splitlines():
                    if "LISTENING" not in line.upper():
                        continue
                    fields = line.split()
                    if len(fields) < 4:
                        continue
                    local = fields[1]
                    pid = fields[-1] if fields[-1].isdigit() else None
                    match = re.match(r"^(.*):(\d+)$", local)
                    if match:
                        note(match.group(1).strip("[]"), match.group(2), pid)
        else:
            rc, out = _pa_run(["ss", "-tln"], timeout=15)
            if rc != 0 or not out.strip():
                rc, out = _pa_run(["netstat", "-tln"], timeout=15)
            if rc == 0:
                for line in out.splitlines():
                    match = re.search(
                        r"(?:LISTEN|\btcp\b).*?(\S+):(\d+)\s", line)
                    if match:
                        note(match.group(1).strip("[]"), match.group(2), None)

        if not listeners:
            return _needs_setup(
                "Listening-port list",
                [
                    "I could not read the listening sockets on this "
                    "machine (the usual tools were unavailable or "
                    "returned nothing).",
                    "Windows: open Terminal and run  netstat -ano | "
                    "findstr LISTENING",
                    "Linux: run  ss -tlnp   and look at the Local "
                    "Address:Port column.",
                    "Ports bound to 127.0.0.1/::1 are local-only; "
                    "0.0.0.0/[::] means reachable from your network.",
                ],
            )

        items = sorted(listeners.values(), key=lambda d: d["port"])
        risky = [d for d in items if d["risk"] and not d["localhost_only"]]
        rows = []
        for d in items[:80]:
            scope = "local-only" if d["localhost_only"] else "network-facing"
            row = "%s:%d (%s)%s" % (
                d["address"], d["port"], scope,
                ", PID " + d["pid"] if d["pid"] else "")
            if d["risk"]:
                row += " -- " + d["risk"]
            rows.append(row)
        if risky:
            speech = ("I found %d listening port(s); %d risky one(s) are "
                      "network-facing: %s. Review the explanations and "
                      "disable or firewall anything you do not use."
                      % (len(items), len(risky),
                         ", ".join(str(d["port"]) for d in risky[:8])))
        else:
            speech = ("I found %d listening port(s) and none of the "
                      "classic risky ones are network-facing. That is a "
                      "good sign, though your router decides what the "
                      "internet can reach." % len(items))
        display = _pa_lines("Listening ports on this PC:", rows)
        display += ("\nNote: this shows what this PC listens on, not "
                    "what your router forwards from the internet - check "
                    "port-forwarding rules in the router too.")
        return _ok(speech, display=display, data={
            "listeners": items[:80], "risky": risky, "ids": [505],
        })
    except Exception:
        return _fail("I could not check listening ports. Nothing was changed.")


# ---------------------------------------------------------------------
# 5. firewall_status / firewall_adjust -- ID 506
# ---------------------------------------------------------------------

@skill(
    ability_id="0506",
    name="firewall_status",
    description="Show whether the firewall profiles are on (ID 506).",
    triggers=["firewall status", "is my firewall on", "check firewall"],
    parameters={"type": "object", "properties": {}, "additionalProperties": False},
    permissions=["system"],
    risk="safe",
    idempotent=True,
)
def firewall_status(params, ctx):
    """ID 506 (firewall manager, read side)."""
    try:
        if _is_windows():
            rc, out = _pa_run(
                ["netsh", "advfirewall", "show", "allprofiles", "state"])
            if rc == 0 and out.strip():
                states = re.findall(r"(?i)state\s+(ON|OFF)", out)
                if states and all(s.upper() == "ON" for s in states):
                    speech = "Windows Firewall is ON for all profiles."
                elif states:
                    speech = ("Windows Firewall has a profile OFF (%s). "
                              "Turn it back on unless you are mid-trouble-"
                              "shooting." % ", ".join(states))
                else:
                    speech = "Here is the firewall state Windows reported."
                return _ok(speech, display=_pa_clip(out, 2000),
                           data={"states": states, "ids": [506]})
            return _needs_setup(
                "Firewall state",
                ["I could not read it (this can need an admin terminal).",
                 "Open Windows Security -> Firewall & network protection "
                 "to see each profile, or run in an admin Terminal: "
                 "netsh advfirewall show allprofiles state"],
            )
        rc, out = _pa_run(["ufw", "status"])
        if rc == 0 and out.strip():
            active = "active" in out.lower() and "inactive" not in out.lower()
            return _ok(
                "ufw firewall is %s." % ("active" if active else "not active"),
                display=_pa_clip(out, 2000), data={"ids": [506]})
        return _guide(
            "Check your firewall",
            ["I could not query a firewall tool here.",
             "Linux: sudo ufw status (or your distro's firewall app).",
             "macOS: System Settings -> Network -> Firewall.",
             "Keep the firewall on, especially on public Wi-Fi."],
            data={"ids": [506]},
        )
    except Exception:
        return _fail("I could not read the firewall status. Nothing was changed.")


@skill(
    ability_id="0506",
    name="firewall_adjust",
    description=(
        "Enable or disable a Windows Firewall profile (ID 506). "
        "Dangerous: only runs after the approval gate. Disabling the "
        "firewall leaves the PC exposed - prefer enable."
    ),
    triggers=["turn on firewall", "enable firewall", "disable firewall"],
    parameters={
        "type": "object",
        "properties": {
            "action": {"type": "string", "enum": ["enable", "disable"]},
            "profile": {
                "type": "string",
                "enum": ["allprofiles", "domainprofile",
                         "privateprofile", "publicprofile"],
            },
        },
        "required": ["action"],
        "additionalProperties": False,
    },
    permissions=["system"],
    risk="dangerous",
    idempotent=True,
)
def firewall_adjust(params, ctx):
    """ID 506 (firewall manager, change side; approval-gated upstream)."""
    try:
        values = _pa_params(params)
        action = values.get("action")
        profile = values.get("profile", "allprofiles")
        if action not in ("enable", "disable"):
            return _fail("Action must be exactly 'enable' or 'disable'. "
                         "Nothing was changed.")
        if profile not in ("allprofiles", "domainprofile",
                           "privateprofile", "publicprofile"):
            return _fail("Unknown firewall profile. Nothing was changed.")
        if not _is_windows():
            return _needs_setup(
                "Windows Firewall",
                ["This adjustment only applies on Windows.",
                 "Linux: sudo ufw enable/disable. macOS: System "
                 "Settings -> Network -> Firewall."],
            )
        state = "on" if action == "enable" else "off"
        rc, out = _pa_run(
            ["netsh", "advfirewall", "set", profile, "state", state],
            timeout=20)
        if rc != 0:
            return _ok(
                "Windows did not apply that change (it usually needs an "
                "admin terminal). The firewall was not changed by me.",
                display=_pa_clip(out, 1500) or "netsh returned an error.",
                data={"changed": False, "action": action,
                      "profile": profile, "ids": [506]},
            )
        rc2, out2 = _pa_run(
            ["netsh", "advfirewall", "show", "allprofiles", "state"])
        warning = (" Warning: with the firewall off this PC is exposed "
                   "to the local network - turn it back on as soon as "
                   "you finish." if action == "disable" else "")
        return _ok(
            "Firewall %s for %s.%s" % (
                "enabled" if action == "enable" else "disabled",
                profile, warning),
            display=_pa_clip(out2, 2000) if rc2 == 0 else _pa_clip(out, 1000),
            data={"changed": True, "action": action,
                  "profile": profile, "ids": [506]},
        )
    except Exception:
        return _fail("I could not adjust the firewall. Verify its state "
                     "in Windows Security before relying on it.")


# ---------------------------------------------------------------------
# 6. defender_scan -- IDs 507, 509
# ---------------------------------------------------------------------

@skill(
    ability_id="0507",
    name="defender_scan",
    description=(
        "Run a Microsoft Defender quick/full scan, show protection "
        "status, or list quarantined/detected threats for review "
        "(IDs 507, 509). Listing only - never deletes anything."
    ),
    triggers=[
        "run antivirus scan", "defender quick scan", "full virus scan",
        "show quarantined files", "antivirus status",
    ],
    parameters={
        "type": "object",
        "properties": {
            "mode": {
                "type": "string",
                "enum": ["quick", "full", "status", "quarantine_list"],
            },
        },
        "additionalProperties": False,
    },
    permissions=["system"],
    risk="confirm",
    idempotent=False,
)
def defender_scan(params, ctx):
    """IDs 507 (antivirus runner), 509 (quarantine review, list only)."""
    try:
        mode = _pa_params(params).get("mode", "status")
        if mode not in ("quick", "full", "status", "quarantine_list"):
            return _fail("Mode must be quick, full, status or quarantine_list.")
        if not _is_windows():
            return _needs_setup(
                "Microsoft Defender",
                ["Defender scans only exist on Windows.",
                 "Linux: keep packages updated and consider ClamAV "
                 "(clamscan) for downloaded files.",
                 "macOS: XProtect runs automatically; keep macOS updated."],
            )
        if mode == "status":
            rc, out = _pa_powershell(
                "Get-MpComputerStatus | Select-Object -Property "
                "AntivirusEnabled,RealTimeProtectionEnabled,"
                "AntivirusSignatureLastUpdated,QuickScanEndTime,"
                "FullScanEndTime | Format-List")
            if rc == 0 and out.strip():
                return _ok("Here is the Defender status Windows reported.",
                           display=_pa_clip(out, 2000),
                           data={"mode": mode, "ids": [507, 509]})
            return _needs_setup(
                "Defender status",
                ["I could not query Defender.",
                 "Open Windows Security -> Virus & threat protection "
                 "to see status and scan history."])
        if mode == "quarantine_list":
            rc, out = _pa_powershell(
                "Get-MpThreatDetection | Select-Object -First 20 "
                "-Property InitialDetectionTime,ThreatID,ActionSuccess,"
                "Resources | Format-List", timeout=30)
            if rc == 0:
                body = out.strip() or "No threat detections were listed."
                return _ok(
                    "These are Defender's recent detections. I have not "
                    "removed or restored anything - review them in "
                    "Windows Security -> Protection history, and only "
                    "restore a file if you are certain it is safe.",
                    display=_pa_clip(body, 3000),
                    data={"mode": mode, "ids": [507, 509]})
            return _needs_setup(
                "Quarantine list",
                ["I could not read Defender detections (may need admin).",
                 "Open Windows Security -> Virus & threat protection -> "
                 "Protection history to review quarantined items."])
        # quick / full scan via MpCmdRun.exe at fixed known locations
        candidates = []
        for base in (os.environ.get("ProgramFiles", r"C:\Program Files"),
                     os.environ.get("ProgramW6432", r"C:\Program Files")):
            candidates.append(Path(base) / "Windows Defender" / "MpCmdRun.exe")
        candidates.append(Path(r"C:\Program Files\Windows Defender\MpCmdRun.exe"))
        exe = None
        for candidate in candidates:
            try:
                if candidate.is_file():
                    exe = str(candidate)
                    break
            except Exception:
                continue
        if not exe:
            return _needs_setup(
                "Defender scanner (MpCmdRun.exe)",
                ["I could not find MpCmdRun.exe in the usual locations.",
                 "Open Windows Security -> Virus & threat protection -> "
                 "Scan options and start a Quick or Full scan there."])
        scan_type = "1" if mode == "quick" else "2"
        timeout = 600 if mode == "quick" else 3600
        rc, out = _pa_run([exe, "-Scan", "-ScanType", scan_type],
                          timeout=timeout)
        if rc is None:
            return _ok(
                "The %s scan did not finish reporting back to me (it may "
                "still be running, or timed out). Check Windows Security "
                "-> Protection history for the result - do not assume "
                "the PC is clean yet." % mode,
                display=_pa_clip(out, 1500),
                data={"mode": mode, "completed": False, "ids": [507, 509]})
        if rc == 0:
            speech = ("Defender %s scan finished and reported no threats. "
                      "Keep signatures updated and scan downloads too."
                      % mode)
        elif rc == 2:
            speech = ("Defender %s scan finished and found threats that "
                      "need action. Open Windows Security -> Protection "
                      "history now and follow its guidance." % mode)
        else:
            speech = ("Defender %s scan ended with code %s. Check "
                      "Windows Security -> Protection history for what "
                      "happened before trusting the result." % (mode, rc))
        return _ok(speech, display=_pa_clip(out, 2500),
                   data={"mode": mode, "returncode": rc,
                         "completed": True, "ids": [507, 509]})
    except Exception:
        return _fail("I could not run the Defender action. Check Windows "
                     "Security manually; nothing was deleted.")


# ---------------------------------------------------------------------
# 7. suspicious_processes -- ID 510
# ---------------------------------------------------------------------

@skill(
    ability_id="0510",
    name="suspicious_processes",
    description=(
        "List the heaviest running programs and flag ones running from "
        "temp/AppData/Downloads-style locations (ID 510). Read-only; "
        "never kills anything."
    ),
    triggers=[
        "suspicious processes", "what is using my cpu",
        "unknown program running", "check running processes",
    ],
    parameters={"type": "object", "properties": {}, "additionalProperties": False},
    permissions=["system"],
    risk="safe",
    idempotent=True,
)
def suspicious_processes(params, ctx):
    """ID 510 (suspicious process spotter)."""
    try:
        processes = []
        if _is_windows():
            rc, out = _pa_run(["tasklist", "/FO", "CSV", "/NH"], timeout=20)
            if rc == 0:
                for line in out.splitlines():
                    fields = re.findall(r'"([^"]*)"', line)
                    if len(fields) < 5:
                        continue
                    mem = re.sub(r"[^0-9]", "", fields[4])
                    processes.append({
                        "name": fields[0], "pid": fields[1],
                        "memory_kb": int(mem) if mem else 0,
                        "path_hint": "",
                    })
            # Best-effort executable paths for flagging only.
            rc, out = _pa_powershell(
                "Get-CimInstance Win32_Process | Select-Object -First 300 "
                "-Property ProcessId,ExecutablePath | ForEach-Object "
                "{ \"$($_.ProcessId)`t$($_.ExecutablePath)\" }", timeout=30)
            if rc == 0:
                paths = {}
                for line in out.splitlines():
                    if "\t" in line:
                        pid, path = line.split("\t", 1)
                        paths[pid.strip()] = path.strip()
                for proc in processes:
                    proc["path_hint"] = paths.get(str(proc["pid"]), "")
        else:
            rc, out = _pa_run(
                ["ps", "-eo", "pid,rss,comm,args", "--sort=-rss"],
                timeout=15)
            if rc == 0:
                for line in out.splitlines()[1:80]:
                    match = re.match(r"\s*(\d+)\s+(\d+)\s+(\S+)\s*(.*)", line)
                    if match:
                        first = match.group(4).split()[0] if match.group(4) else ""
                        processes.append({
                            "name": match.group(3), "pid": match.group(1),
                            "memory_kb": int(match.group(2)),
                            "path_hint": first,
                        })

        if not processes:
            return _needs_setup(
                "Process list",
                ["I could not read the running processes here.",
                 "Windows: Ctrl+Shift+Esc opens Task Manager - sort by "
                 "Memory and check each unfamiliar name's publisher.",
                 "Linux: run  ps aux --sort=-%mem | head  in a terminal."])

        for proc in processes:
            proc["flags"] = _pa_suspicious_reasons(
                proc["name"] + " " + proc.get("path_hint", ""))
            if re.search(r"^[a-z0-9]{8,}\.exe$", proc["name"].lower()) and \
                    not re.search(r"[aeiou]", proc["name"].lower()):
                proc["flags"].append("random-looking name")
        processes.sort(key=lambda p: p["memory_kb"], reverse=True)
        top = processes[:15]
        flagged = [p for p in processes if p["flags"]]

        rows = []
        for p in top:
            row = "%s (PID %s, %.0f MB)" % (
                p["name"], p["pid"], p["memory_kb"] / 1024.0)
            if p.get("path_hint"):
                row += " - " + _pa_clip(p["path_hint"], 120)
            if p["flags"]:
                row += "  [flag: " + ", ".join(p["flags"][:3]) + "]"
            rows.append(row)
        if flagged:
            speech = ("I flagged %d process(es) worth a second look: %s. "
                      "A flag is not proof of malware - verify the "
                      "publisher in Task Manager and scan the file with "
                      "Defender before ending anything."
                      % (len(flagged),
                         ", ".join(p["name"] for p in flagged[:5])))
        else:
            speech = ("Nothing in the heaviest processes runs from a "
                      "temp/AppData-style location. That is reassuring, "
                      "not a guarantee - names alone cannot prove a "
                      "program is clean.")
        display = _pa_lines("Heaviest processes:", rows)
        display += ("\nLimits: I see names, memory and (when Windows "
                    "allows) paths - not code signatures. For certainty, "
                    "right-click a process in Task Manager -> Properties "
                    "-> Digital Signatures, and run a Defender scan.")
        return _ok(speech, display=display, data={
            "top": top, "flagged": flagged[:20], "ids": [510]})
    except Exception:
        return _fail("I could not inspect running processes. Nothing was changed.")


# ---------------------------------------------------------------------
# 8. startup_entries_check -- ID 511
# ---------------------------------------------------------------------

@skill(
    ability_id="0511",
    name="startup_entries_check",
    description=(
        "List programs set to start at sign-in (registry Run keys and "
        "Startup folders) and flag suspicious locations/commands "
        "(ID 511). Read-only."
    ),
    triggers=[
        "startup programs", "what starts with windows",
        "check startup entries", "programs on boot",
    ],
    parameters={"type": "object", "properties": {}, "additionalProperties": False},
    permissions=["system", "files"],
    risk="safe",
    idempotent=True,
)
def startup_entries_check(params, ctx):
    """ID 511 (startup threat checker)."""
    try:
        entries = []
        if _is_windows():
            run_keys = [
                r"HKCU\Software\Microsoft\Windows\CurrentVersion\Run",
                r"HKLM\Software\Microsoft\Windows\CurrentVersion\Run",
                r"HKCU\Software\Microsoft\Windows\CurrentVersion\RunOnce",
                r"HKLM\Software\Microsoft\Windows\CurrentVersion\RunOnce",
            ]
            for key in run_keys:
                rc, out = _pa_run(["reg", "query", key], timeout=15)
                if rc != 0:
                    continue
                for line in out.splitlines():
                    match = re.match(
                        r"\s+(.+?)\s+REG_(?:SZ|EXPAND_SZ)\s+(.+)$", line)
                    if match:
                        entries.append({
                            "source": key.split("\\")[0] + " Run",
                            "name": match.group(1).strip(),
                            "command": _pa_clip(match.group(2).strip(), 250),
                        })
            folders = []
            appdata = os.environ.get("APPDATA", "")
            programdata = os.environ.get("ProgramData", r"C:\ProgramData")
            if appdata:
                folders.append(Path(appdata) / "Microsoft" / "Windows" /
                               "Start Menu" / "Programs" / "Startup")
            folders.append(Path(programdata) / "Microsoft" / "Windows" /
                           "Start Menu" / "Programs" / "Startup")
            for folder in folders:
                try:
                    if folder.is_dir():
                        for item in sorted(folder.iterdir())[:50]:
                            if item.name.lower() != "desktop.ini":
                                entries.append({
                                    "source": "Startup folder",
                                    "name": item.name, "command": item.name,
                                })
                except Exception:
                    continue
        else:
            for folder in (Path.home() / ".config" / "autostart",
                           Path("/etc/xdg/autostart")):
                try:
                    if folder.is_dir():
                        for item in sorted(folder.iterdir())[:50]:
                            if item.suffix == ".desktop":
                                entries.append({
                                    "source": str(folder),
                                    "name": item.name, "command": item.name,
                                })
                except Exception:
                    continue

        if not entries:
            return _ok(
                "I found no startup entries I could read. That can also "
                "mean access was limited, so glance at Task Manager -> "
                "Startup apps (Windows) to confirm.",
                data={"entries": [], "ids": [511]})

        for entry in entries:
            entry["flags"] = _pa_suspicious_reasons(
                entry["name"] + " " + entry["command"])
        flagged = [e for e in entries if e["flags"]]
        rows = []
        for e in entries[:60]:
            row = "[%s] %s -> %s" % (e["source"], e["name"], e["command"])
            if e["flags"]:
                row += "  [flag: " + ", ".join(e["flags"][:3]) + "]"
            rows.append(row)
        if flagged:
            speech = ("%d startup entr%s look suspicious: %s. Do not "
                      "delete blindly - disable the entry in Task "
                      "Manager -> Startup apps, run a Defender full "
                      "scan, and only remove what you do not recognise."
                      % (len(flagged), "y" if len(flagged) == 1 else "ies",
                         ", ".join(e["name"] for e in flagged[:5])))
        else:
            speech = ("I found %d startup entr%s and none run from "
                      "temp/AppData-style locations or use script-host "
                      "tricks. Still, disable anything you do not use."
                      % (len(entries), "y" if len(entries) == 1 else "ies"))
        display = _pa_lines("Startup entries (%d):" % len(entries), rows)
        display += ("\nNote: scheduled tasks and services can also "
                    "auto-start; this covers the common Run keys and "
                    "Startup folders.")
        return _ok(speech, display=display, data={
            "entries": entries[:60], "flagged": flagged, "ids": [511]})
    except Exception:
        return _fail("I could not read startup entries. Nothing was changed.")


# ---------------------------------------------------------------------
# 9. browser_extensions_audit -- ID 512
# ---------------------------------------------------------------------

@skill(
    ability_id="0512",
    name="browser_extensions_audit",
    description=(
        "List installed Chrome/Edge/Firefox extension IDs found in "
        "browser profile folders (names/IDs only - no browsing data or "
        "credentials are read) with review guidance (ID 512)."
    ),
    triggers=[
        "audit browser extensions", "check extensions",
        "risky extensions", "what extensions do i have",
    ],
    parameters={"type": "object", "properties": {}, "additionalProperties": False},
    permissions=["files", "browser"],
    risk="safe",
    idempotent=True,
)
def browser_extensions_audit(params, ctx):
    """ID 512 (browser extension auditor; IDs/names only)."""
    try:
        found = []

        def scan_chromium(browser, user_data):
            try:
                if not user_data.is_dir():
                    return
                profiles = [user_data / "Default"]
                profiles += sorted(user_data.glob("Profile *"))[:10]
                for profile in profiles:
                    ext_dir = profile / "Extensions"
                    if not ext_dir.is_dir():
                        continue
                    for item in sorted(ext_dir.iterdir())[:100]:
                        if item.is_dir() and item.name != "Temp":
                            found.append({
                                "browser": browser,
                                "profile": profile.name,
                                "extension_id": item.name,
                            })
            except Exception:
                return

        def scan_firefox(profiles_root):
            try:
                if not profiles_root.is_dir():
                    return
                for profile in sorted(profiles_root.iterdir())[:10]:
                    ext_dir = profile / "extensions"
                    if not ext_dir.is_dir():
                        continue
                    for item in sorted(ext_dir.iterdir())[:100]:
                        found.append({
                            "browser": "Firefox",
                            "profile": profile.name,
                            "extension_id": item.name,
                        })
            except Exception:
                return

        if _is_windows():
            local = os.environ.get("LOCALAPPDATA", "")
            roaming = os.environ.get("APPDATA", "")
            if local:
                scan_chromium("Chrome", Path(local) / "Google" / "Chrome" /
                              "User Data")
                scan_chromium("Edge", Path(local) / "Microsoft" / "Edge" /
                              "User Data")
            if roaming:
                scan_firefox(Path(roaming) / "Mozilla" / "Firefox" / "Profiles")
        else:
            home = Path.home()
            scan_chromium("Chrome", home / ".config" / "google-chrome")
            scan_chromium("Chromium", home / ".config" / "chromium")
            scan_chromium("Edge", home / ".config" / "microsoft-edge")
            scan_firefox(home / ".mozilla" / "firefox")
            scan_firefox(home / "snap" / "firefox" / "common" /
                         ".mozilla" / "firefox")

        guide_steps = [
            "Open chrome://extensions (or edge://extensions, "
            "about:addons in Firefox) and match each ID below to a name.",
            "Remove anything you do not recognise or no longer use - "
            "every extension is code that can see pages you visit.",
            "For keepers, open Details and limit site access to "
            "'On click' or specific sites where possible.",
            "Be extra wary of coupon/PDF-converter extensions and any "
            "that changed owner or suddenly asked for new permissions.",
            "Only install from the official store, and check the "
            "publisher and recent reviews first.",
        ]
        if not found:
            return _guide(
                "No browser extensions found",
                ["I found no extension folders in the usual Chrome, "
                 "Edge or Firefox profile locations. You may use a "
                 "different browser/profile, or have none installed. "
                 "That is the safest state - keep it that way."]
                + guide_steps,
                data={"extensions": [], "ids": [512]},
            )
        rows = ["%s (%s): %s" % (e["browser"], e["profile"],
                                 e["extension_id"]) for e in found[:80]]
        speech = ("I found %d installed extension(s) across your "
                  "browsers. I only read their IDs, not your browsing "
                  "data. Review the list - remove anything unfamiliar, "
                  "because extensions can read pages you open."
                  % len(found))
        display = _pa_lines("Installed extensions (IDs only):", rows)
        display += "\n\nReview steps:\n" + "\n".join(
            "- " + s for s in guide_steps)
        return _ok(speech, display=display, data={
            "extensions": found[:80], "ids": [512]})
    except Exception:
        return _fail("I could not audit browser extensions. Nothing was changed.")


# ---------------------------------------------------------------------
# 10. disk_backup_check -- IDs 532, 533, 534
# ---------------------------------------------------------------------

@skill(
    ability_id="0532",
    name="disk_backup_check",
    description=(
        "Check disk encryption (BitLocker), verify a backup file you "
        "point to (zip integrity test when possible), and report "
        "ransomware folder-protection status with guidance "
        "(IDs 532, 533, 534)."
    ),
    triggers=[
        "is bitlocker on", "check my backup", "verify backup",
        "ransomware protection", "disk encryption check",
    ],
    parameters={
        "type": "object",
        "properties": {
            "backup_path": {
                "type": "string",
                "description": "Optional path to a backup file inside your allowed folders.",
            },
        },
        "additionalProperties": False,
    },
    permissions=["system", "files"],
    risk="safe",
    idempotent=True,
)
def disk_backup_check(params, ctx):
    """IDs 532 (BitLocker), 533 (backup integrity), 534 (ransomware guard)."""
    try:
        values = _pa_params(params)
        rows = []
        data = {"ids": [532, 533, 534]}

        if _is_windows():
            rc, out = _pa_run(["manage-bde", "-status", "C:"])
            if rc == 0 and re.search(r"(?i)protection\s+on", out):
                rows.append("BitLocker (C:): protection ON.")
                data["bitlocker"] = "on"
            elif rc == 0 and re.search(r"(?i)protection\s+off", out):
                rows.append("BitLocker (C:): protection OFF - enable it "
                            "in Settings -> Privacy & security -> Device "
                            "encryption, and store the recovery key offline.")
                data["bitlocker"] = "off"
            else:
                rows.append("BitLocker (C:): could not read state (may "
                            "need admin, or this Windows edition uses "
                            "Device Encryption instead - check Settings).")
                data["bitlocker"] = "unknown"

            rc, out = _pa_powershell(
                "(Get-MpPreference).EnableControlledFolderAccess")
            cfa = out.strip().splitlines()[-1].strip() if out.strip() else ""
            if rc == 0 and cfa == "1":
                rows.append("Controlled Folder Access (ransomware "
                            "guard): ON.")
                data["controlled_folder_access"] = "on"
            elif rc == 0 and cfa in ("0", "2"):
                rows.append("Controlled Folder Access: %s - consider "
                            "enabling it in Windows Security -> Virus & "
                            "threat protection -> Ransomware protection."
                            % ("audit-only" if cfa == "2" else "OFF"))
                data["controlled_folder_access"] = "audit" if cfa == "2" else "off"
            else:
                rows.append("Controlled Folder Access: could not read "
                            "state; check Windows Security -> Ransomware "
                            "protection.")
                data["controlled_folder_access"] = "unknown"
        else:
            rows.append("Disk encryption: check for LUKS with  lsblk -f  "
                        "(crypto_LUKS) or FileVault in macOS settings - "
                        "I cannot confirm it from here.")
            data["bitlocker"] = "not_windows"
            rows.append("Ransomware guard: keep versioned/offline "
                        "backups; snapshots alone on the same disk are "
                        "not enough.")
            data["controlled_folder_access"] = "not_windows"

        backup_path = values.get("backup_path")
        if backup_path:
            if not isinstance(backup_path, str) or len(backup_path) > 500:
                return _fail("That backup path does not look valid.")
            scoped = _scoped_path(ctx, backup_path)
            if scoped is None:
                return _guide(
                    "Backup path outside allowed folders",
                    ["For safety I only inspect files inside your "
                     "allowed folders (Documents/Desktop/home or your "
                     "configured Sunday roots).",
                     "Move/copy the backup there, or point me to the "
                     "copy in an allowed folder. I did not read the "
                     "file you named."],
                    data=data,
                )
            target = Path(scoped)
            if not target.is_file():
                rows.append("Backup file: not found at the path given.")
                data["backup"] = {"exists": False}
            else:
                size = target.stat().st_size
                age_days = max(0.0, (time.time() - target.stat().st_mtime)
                               / 86400.0)
                info = {"exists": True, "size_bytes": size,
                        "age_days": round(age_days, 1),
                        "name": target.name}
                rows.append("Backup file: %s, %.1f MB, modified %.1f "
                            "day(s) ago." % (target.name, size / 1e6,
                                             age_days))
                if age_days > 30:
                    rows.append("That backup is over a month old - make "
                                "a fresh one.")
                if target.suffix.lower() == ".zip":
                    zip_module = globals().get("zipfile")
                    if zip_module is not None and size <= 4_000_000_000:
                        try:
                            with zip_module.ZipFile(str(target)) as archive:
                                bad = archive.testzip()
                                count = len(archive.namelist())
                            if bad is None:
                                rows.append("Zip integrity: OK (%d file(s) "
                                            "passed CRC checks)." % count)
                                info["zip_test"] = "ok"
                                info["zip_entries"] = count
                            else:
                                rows.append("Zip integrity: FAILED at %s "
                                            "- this backup may not restore. "
                                            "Make a new backup now." % bad)
                                info["zip_test"] = "failed"
                        except Exception:
                            rows.append("Zip integrity: could not open "
                                        "it as a zip - it may be corrupt "
                                        "or encrypted.")
                            info["zip_test"] = "unreadable"
                    else:
                        try:
                            with open(str(target), "rb") as handle:
                                header = handle.read(4)
                        except Exception:
                            header = b""
                        if header[:2] == b"PK":
                            rows.append("Zip header looks valid, but a "
                                        "full integrity test was not "
                                        "available here - test-restore "
                                        "one file to be sure.")
                            info["zip_test"] = "header_only"
                        else:
                            rows.append("This .zip does not start with a "
                                        "zip header - it may be corrupt "
                                        "or misnamed.")
                            info["zip_test"] = "bad_header"
                data["backup"] = info
        else:
            rows.append("No backup file given - pass backup_path to have "
                        "me verify one (zip files get an integrity test).")

        rows += [
            "Backup rule of thumb: 3 copies, 2 different media, 1 "
            "offline/offsite - ransomware cannot encrypt what is unplugged.",
            "Test-restore one important file every month; an untested "
            "backup is a hope, not a backup.",
        ]
        speech = "Disk and backup check done. " + " ".join(rows[:2])
        return _ok(speech, display=_pa_lines("Disk / backup / ransomware:",
                                             rows), data=data)
    except Exception:
        return _fail("I could not finish the disk/backup check. "
                     "Nothing was changed.")


# ---------------------------------------------------------------------
# 11. vpn_dns_status -- IDs 535, 536
# ---------------------------------------------------------------------

@skill(
    ability_id="0535",
    name="vpn_dns_status",
    description=(
        "Show the DNS servers in use and whether a VPN-style network "
        "adapter appears active, with guidance on safe DNS/VPN use "
        "(IDs 535, 536). Read-only; changes nothing, needs no credentials."
    ),
    triggers=[
        "vpn status", "is my vpn on", "what dns am i using",
        "check dns", "dns protector",
    ],
    parameters={"type": "object", "properties": {}, "additionalProperties": False},
    permissions=["network", "system"],
    risk="safe",
    idempotent=True,
)
def vpn_dns_status(params, ctx):
    """IDs 535 (VPN manager guide/status), 536 (DNS protector status)."""
    try:
        gateway, dns = _pa_gateway_and_dns()
        adapters = []
        vpn_hints = ("vpn", "wireguard", "openvpn", "tap-windows", "tun",
                     "tailscale", "nordlynx", "proton", "mullvad",
                     "expressvpn", "surfshark", "wintun", "wg")
        if _is_windows():
            rc, out = _pa_powershell(
                "Get-NetAdapter | Select-Object -Property Name,"
                "InterfaceDescription,Status | Format-Table -AutoSize",
                timeout=25)
            if rc == 0:
                for line in out.splitlines():
                    stripped = line.strip()
                    if not stripped or stripped.startswith("-") or \
                            stripped.lower().startswith("name"):
                        continue
                    adapters.append(_pa_clip(stripped, 160))
        else:
            rc, out = _pa_run(["ip", "-o", "link", "show"], timeout=10)
            if rc == 0:
                for line in out.splitlines()[:30]:
                    match = re.search(r"\d+:\s+([^:@\s]+)", line)
                    if match:
                        state = "UP" if "state UP" in line else "down/other"
                        adapters.append("%s (%s)" % (match.group(1), state))

        vpn_like = [a for a in adapters
                    if any(h in a.lower() for h in vpn_hints)]
        rows = [
            "DNS servers: " + (", ".join(dns) if dns else
                               "could not detect"),
            "Default gateway: " + (gateway or "could not detect"),
        ]
        if adapters:
            rows.append("Adapters: " + "; ".join(adapters[:12]))
        rows.append("VPN-style adapter: " + (
            "; ".join(vpn_like[:4]) if vpn_like else
            "none detected (a VPN may still run inside an app/browser, "
            "which I cannot see)"))
        steps = [
            "Well-known privacy DNS options people choose: 1.1.1.1 "
            "(Cloudflare), 9.9.9.9 (Quad9, blocks known malware domains), "
            "8.8.8.8 (Google). Changing DNS is a router/adapter setting "
            "- I will not change it silently.",
            "If your DNS is an address you do not recognise and you "
            "never set it, check the router for hijacked DNS settings.",
            "On public Wi-Fi, turn your VPN on before email/banking and "
            "confirm the app says Connected; a VPN hides traffic from "
            "the local network, not from the VPN provider itself.",
            "Pick VPNs with independent audits and no-logs policies; "
            "avoid free VPNs that sell browsing data.",
        ]
        speech = ("You are using DNS %s. %s" % (
            ", ".join(dns) if dns else "I could not detect",
            "A VPN-style adapter appears present: " + vpn_like[0]
            if vpn_like else
            "No VPN-style adapter is visible, so a system VPN is "
            "probably off."))
        display = _pa_lines("VPN / DNS status:", rows)
        display += "\n\nGuidance:\n" + "\n".join("- " + s for s in steps)
        return _ok(speech, display=display, data={
            "dns": dns, "gateway": gateway, "adapters": adapters[:12],
            "vpn_like": vpn_like, "ids": [535, 536]})
    except Exception:
        return _fail("I could not read VPN/DNS status. Nothing was changed.")


# ---------------------------------------------------------------------
# 12. update_status -- ID 538
# ---------------------------------------------------------------------

@skill(
    ability_id="0538",
    name="update_status",
    description=(
        "Report recent installed updates / last update check where the "
        "OS allows, with guidance to enable automatic security patches "
        "(ID 538)."
    ),
    triggers=[
        "check for updates", "are updates installed",
        "security patches", "windows update status",
    ],
    parameters={"type": "object", "properties": {}, "additionalProperties": False},
    permissions=["system"],
    risk="safe",
    idempotent=True,
)
def update_status(params, ctx):
    """ID 538 (security update checker)."""
    try:
        rows = []
        data = {"ids": [538]}
        if _is_windows():
            rc, out = _pa_run(
                ["reg", "query",
                 r"HKLM\SOFTWARE\Microsoft\Windows\CurrentVersion"
                 r"\WindowsUpdate\Auto Update\Results\Detect",
                 "/v", "LastSuccessTime"], timeout=15)
            if rc == 0:
                match = re.search(r"LastSuccessTime\s+REG_SZ\s+(.+)", out)
                if match:
                    rows.append("Last successful Windows Update check: "
                                + match.group(1).strip())
                    data["last_check"] = match.group(1).strip()
            rc, out = _pa_powershell(
                "Get-HotFix | Sort-Object InstalledOn -Descending | "
                "Select-Object -First 5 -Property HotFixID,InstalledOn,"
                "Description | Format-Table -AutoSize", timeout=30)
            if rc == 0 and out.strip():
                rows.append("Most recent installed updates:\n"
                            + _pa_clip(out.strip(), 1200))
            if not rows:
                return _needs_setup(
                    "Windows Update history",
                    ["I could not read update history here.",
                     "Open Settings -> Windows Update to see status, "
                     "install pending updates, and turn on 'Get the "
                     "latest updates as soon as they're available'.",
                     "Restart when asked - many patches only apply "
                     "after a reboot."])
        elif platform.system() == "Linux":
            stamp = Path("/var/lib/apt/periodic/update-success-stamp")
            try:
                if stamp.is_file():
                    age = (time.time() - stamp.stat().st_mtime) / 86400.0
                    rows.append("Package lists last refreshed %.1f "
                                "day(s) ago (apt stamp)." % age)
                    data["apt_stamp_age_days"] = round(age, 1)
            except Exception:
                pass
            rows.append("Install security updates with your distro's "
                        "updater, or: sudo apt update && sudo apt "
                        "upgrade (Debian/Ubuntu). Enable unattended "
                        "security upgrades if available.")
        else:
            rows.append("Open System Settings -> General -> Software "
                        "Update (macOS) and enable automatic updates, "
                        "including security responses.")
        rows += [
            "Also update your browser, and uninstall software you no "
            "longer use - old apps are a common entry point.",
            "Restart at least weekly so patches actually apply.",
        ]
        speech = ("Update status: " + rows[0].splitlines()[0]
                  if rows else "See the update guidance.")
        return _ok(speech, display=_pa_lines("Security updates:", rows),
                   data=data)
    except Exception:
        return _fail("I could not read update status. Nothing was changed.")


# ---------------------------------------------------------------------
# 13. login_events -- IDs 540, 541, 582, 586
# ---------------------------------------------------------------------

@skill(
    ability_id="0540",
    name="login_events",
    description=(
        "Summarise recent failed sign-ins / Windows security events "
        "from your own PC, or show the tail of Sunday's own audit log "
        "with secrets redacted (IDs 540, 541, 582, 586)."
    ),
    triggers=[
        "failed login attempts", "who tried to sign in",
        "security log", "audit trail", "command history",
    ],
    parameters={
        "type": "object",
        "properties": {
            "mode": {
                "type": "string",
                "enum": ["failed_logins", "security_log", "audit_trail"],
            },
        },
        "additionalProperties": False,
    },
    permissions=["system", "files"],
    risk="safe",
    idempotent=True,
)
def login_events(params, ctx):
    """IDs 540, 541 (Windows logon/security events), 582, 586 (audit)."""
    try:
        mode = _pa_params(params).get("mode", "failed_logins")
        if mode not in ("failed_logins", "security_log", "audit_trail"):
            return _fail("Mode must be failed_logins, security_log or "
                         "audit_trail.")

        if mode == "audit_trail":
            candidates = []
            try:
                candidates.append(Path(_storage(ctx)) / "sunday_audit.jsonl")
            except Exception:
                pass
            candidates += [
                Path.cwd() / "sunday_audit.jsonl",
                Path.home() / "sunday_audit.jsonl",
                Path.home() / ".sunday" / "sunday_audit.jsonl",
            ]
            log_path = None
            for candidate in candidates:
                try:
                    if candidate.is_file():
                        log_path = candidate
                        break
                except Exception:
                    continue
            if log_path is None:
                return _guide(
                    "Sunday audit trail",
                    ["I could not find sunday_audit.jsonl near the "
                     "working folder, your home folder, or Sunday's "
                     "plugin storage.",
                     "Once Sunday's audit logging is writing that file, "
                     "ask me again and I will show the last 20 entries "
                     "with token-looking values redacted."],
                    data={"mode": mode, "ids": [540, 541, 582, 586]},
                )
            try:
                size = log_path.stat().st_size
                with open(str(log_path), "rb") as handle:
                    handle.seek(max(0, size - 65536))
                    tail = handle.read(65536).decode("utf-8", "replace")
                lines = [ln for ln in tail.splitlines() if ln.strip()][-20:]
            except Exception:
                return _fail("I found the audit log but could not read it.")
            shown = [_pa_clip(_pa_redact(ln), 300) for ln in lines]
            return _ok(
                "Here are the last %d Sunday audit entries, with "
                "token-looking values redacted." % len(shown),
                display=_pa_lines("Sunday audit trail (last %d):"
                                  % len(shown), shown),
                data={"mode": mode, "entries_shown": len(shown),
                      "ids": [540, 541, 582, 586]},
            )

        if not _is_windows():
            return _needs_setup(
                "Windows security event log",
                ["Failed sign-in reporting here uses the Windows "
                 "Security log, so it needs Windows.",
                 "Linux: sudo journalctl -u ssh --since today, or "
                 "lastb for failed logins (may need sudo).",
                 "macOS: Console app -> search for authentication "
                 "failures, or: log show --predicate "
                 "'eventMessage contains \"authentication\"' --last 1d"],
            )

        if mode == "failed_logins":
            script = (
                "Get-WinEvent -FilterHashtable @{LogName='Security';"
                "Id=4625} -MaxEvents 20 -ErrorAction Stop | "
                "Select-Object -Property TimeCreated,Id,Message | "
                "Format-List")
            title = "Recent failed sign-ins (event 4625)"
            empty_note = ("No failed sign-in events were returned. That "
                          "may mean none happened, the log was cleared, "
                          "or auditing is limited - it is not proof "
                          "nobody tried.")
        else:
            script = (
                "Get-WinEvent -FilterHashtable @{LogName='Security';"
                "Id=4624,4625,4672,4720,4732,4740} -MaxEvents 20 "
                "-ErrorAction Stop | Select-Object -Property "
                "TimeCreated,Id,Message | Format-List")
            title = "Recent security events (logons, lockouts, account changes)"
            empty_note = ("No matching security events were returned; "
                          "reading this log usually needs an admin "
                          "terminal.")
        rc, out = _pa_powershell(script, timeout=30)
        if rc != 0 or not out.strip():
            return _needs_setup(
                title,
                ["I could not read the Windows Security log - it "
                 "usually requires administrator rights.",
                 "Open Event Viewer -> Windows Logs -> Security and "
                 "filter for event 4625 (failed logon) / 4624 "
                 "(successful logon).",
                 "Many failures for accounts you do not use, or from "
                 "the internet, means: disable Remote Desktop exposure, "
                 "use a strong unique password + two-factor login, and "
                 "consider account lockout policy."],
            )
        body = _pa_clip(_pa_redact(out.strip()), 4000)
        count = len(re.findall(r"TimeCreated\s*:", body))
        speech = ("I found %d recent event(s). %s Review times, account "
                  "names and source addresses you do not recognise."
                  % (count, "" if count else empty_note))
        return _ok(speech, display=title + ":\n" + body,
                   data={"mode": mode, "events_shown": count,
                         "ids": [540, 541, 582, 586]})
    except Exception:
        return _fail("I could not read login/audit events. Nothing was changed.")
# Part B (fragment): passwords, phishing, downloads, encryption, privacy guides.
# Defensive only. Passwords/passphrases are never echoed, logged, or stored.

def _b_schema(props, required=None):
    return {"type": "object", "properties": props, "required": required or [],
            "additionalProperties": False}

def _b_p(params):
    return params if isinstance(params, dict) else {}

def _b_s(params, key, default=""):
    v = _b_p(params).get(key, default)
    return v.strip() if isinstance(v, str) else default

def _b_i(params, key, default, lo, hi):
    try:
        return max(lo, min(hi, int(_b_p(params).get(key, default))))
    except Exception:
        return default

def _b_bool(params, key, default=True):
    v = _b_p(params).get(key, default)
    return v if isinstance(v, bool) else default

def _b_log2(x):
    if x <= 1:
        return 0.0
    n, v = 0, float(x)
    while v >= 2.0:
        v /= 2.0; n += 1
    frac, step = 0.0, 0.5
    for _ in range(24):
        v *= v
        if v >= 2.0:
            v /= 2.0; frac += step
        step /= 2.0
    return n + frac

def _b_mask_email(email):
    if "@" not in email:
        return "***"
    local, domain = email.rsplit("@", 1)
    return (local[:1] + "***@" + domain) if local else "***@" + domain

def _b_domain_of(value):
    m = re.search(r"@([A-Za-z0-9.-]+\.[A-Za-z]{2,})", value or "")
    return m.group(1).lower().strip(".") if m else ""

def _b_lev(a, b):
    if abs(len(a) - len(b)) > 3:
        return 99
    prev = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        cur = [i]
        for j, cb in enumerate(b, 1):
            cur.append(min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (ca != cb)))
        prev = cur
    return prev[-1]

def _b_magic(head):
    sigs = [(b"MZ", "windows-executable"), (b"\x7fELF", "linux-executable"),
            (b"%PDF", "pdf"), (b"PK\x03\x04", "zip-container"),
            (b"\x89PNG", "png"), (b"\xff\xd8\xff", "jpeg"), (b"GIF8", "gif"),
            (b"Rar!", "rar"), (b"7z\xbc\xaf", "7z"), (b"\x1f\x8b", "gzip"),
            (b"#!", "script"), (b"\xd0\xcf\x11\xe0", "ole-office")]
    for sig, name in sigs:
        if head.startswith(sig):
            return name
    return "unknown"

def _b_hash_file(path):
    h, size = hashlib.sha256(), 0
    with open(path, "rb") as fh:
        while True:
            chunk = fh.read(1024 * 1024)
            if not chunk:
                break
            h.update(chunk); size += len(chunk)
    return h.hexdigest(), size

def _b_contains(path, needles, cap=25 * 1024 * 1024):
    """Case-insensitive byte search (e.g. vbaProject.bin inside an Office zip)."""
    found, tail = [], b""
    try:
        with open(path, "rb") as fh:
            read = 0
            while read < cap:
                chunk = fh.read(1024 * 1024)
                if not chunk:
                    break
                read += len(chunk)
                blob = (tail + chunk).lower()
                for n in needles:
                    if n.lower() in blob and n not in found:
                        found.append(n)
                tail = chunk[-64:]
    except Exception:
        return found
    return found

def _b_b64url(raw):
    alpha = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789-_"
    out = ""
    for i in range(0, len(raw), 3):
        part = raw[i:i + 3]
        n = int.from_bytes(part + b"\x00" * (3 - len(part)), "big")
        chars = alpha[(n >> 18) & 63] + alpha[(n >> 12) & 63] + alpha[(n >> 6) & 63] + alpha[n & 63]
        out += chars[:len(part) + 1] + "=" * (3 - len(part))
    return out.encode("ascii")

# ---------------------------------------------------------------- 0513/0516
_B_COMMON = set("""password 123456 123456789 12345678 qwerty abc123 football monkey letmein
dragon master sunshine princess welcome shadow superman michael ninja mustang password1
123123 654321 charlie aa123456 donald freepass whatever qazwsx trustno1 starwars pokemon
batman login admin passw0rd hello freedom whatever1 iloveyou 1q2w3e4r qwerty123 india
mumbai delhi cricket sachin rahul priya anjali rohit virat krishna ganesh shiva password123
changeme secret computer internet samsung google facebook whatsapp""".split())

@skill(ability_id="0513", name="password_strength_check",
       description="Rate a password's strength locally (entropy, common/pattern checks) and give reuse guidance. The password is never stored or echoed. Covers 0513 and 0516.",
       triggers=["check my password strength", "is this password strong", "password reused everywhere"],
       parameters=_b_schema({
           "password": {"type": "string", "description": "Password to rate; never stored or echoed."},
           "sites_used": {"type": "integer", "minimum": 1, "maximum": 1000,
                          "description": "How many sites use this same password, if known."}},
           ["password"]),
       permissions=["system"], risk="safe", idempotent=True)
def password_strength_check(params, ctx):
    try:
        pw = _b_p(params).get("password")
        if not isinstance(pw, str) or not pw:
            return _fail("Give me a password to rate. I check it locally and never store or repeat it.")
        sites = _b_i(params, "sites_used", 1, 1, 1000)
        issues, pool = [], 0
        classes = {"lowercase": any(c.islower() for c in pw), "uppercase": any(c.isupper() for c in pw),
                   "digits": any(c.isdigit() for c in pw),
                   "symbols": any(not c.isalnum() and not c.isspace() for c in pw)}
        pool = (26 if classes["lowercase"] else 0) + (26 if classes["uppercase"] else 0) + \
               (10 if classes["digits"] else 0) + (33 if classes["symbols"] else 0) + \
               (1 if any(c.isspace() for c in pw) else 0)
        entropy = len(pw) * _b_log2(max(pool, 2))
        low = pw.lower()
        leet = low.translate(str.maketrans("013457@$!", "oieasgsai"))
        stripped = re.sub(r"[^a-z]", "", leet)
        alpha_only = re.sub(r"[^a-z]", "", low)
        if low in _B_COMMON or stripped in _B_COMMON or alpha_only in _B_COMMON or \
                any(len(c) >= 6 and (alpha_only.startswith(c) or stripped.startswith(c))
                    for c in _B_COMMON):
            issues.append("It is (or is built from) a very common password attackers try first.")
            entropy = min(entropy, 12.0)
        if len(pw) < 12:
            issues.append("Shorter than 12 characters; length matters more than symbols.")
        if sum(classes.values()) < 3:
            issues.append("Uses fewer than 3 character types (lower/upper/digits/symbols).")
        if re.search(r"(.)\1\1", pw):
            issues.append("Has a character repeated 3+ times in a row."); entropy -= 6
        if re.search(r"(012|123|234|345|456|567|678|789|abc|bcd|cde|xyz|qwerty|asdf|zxcv)", low):
            issues.append("Contains a keyboard/sequence run like 123, abc or qwerty."); entropy -= 8
        if re.search(r"(19|20)\d\d", pw):
            issues.append("Contains a year, which is easy to guess from profiles."); entropy -= 5
        if re.search(r"^[A-Z][a-z]+\d{1,4}[!@#$]?$", pw):
            issues.append("Follows the predictable Word+digits+symbol pattern."); entropy -= 8
        entropy = max(4.0, round(entropy, 1))
        rating = ("very weak" if entropy < 28 else "weak" if entropy < 45 else
                  "fair" if entropy < 65 else "strong" if entropy < 90 else "very strong")
        advice = ["Use a unique 16+ character passphrase or a password manager-generated password per site.",
                  "Turn on two-factor authentication, especially for email and banking."]
        if sites > 1:
            advice.insert(0, "REUSED on %d sites: if one site leaks, attackers try it everywhere "
                             "(credential stuffing). Change it first on email, banking, then the rest, "
                             "making each one different." % sites)
        else:
            advice.insert(0, "Reuse check (0516): I cannot see your other accounts and never store this "
                             "password. If you use it anywhere else, treat that as the biggest risk and "
                             "make every site unique; a password manager's reuse report can list duplicates safely.")
        data = {"rating": rating, "entropy_bits_estimate": entropy, "length": len(pw),
                "character_classes": [k for k, v in classes.items() if v],
                "issues": issues, "advice": advice, "sites_used": sites, "stored": False}
        display = "Password (%s, %d chars): %s, ~%.0f bits entropy.\n%s\n%s" % (
            "•" * min(len(pw), 20), len(pw), rating, entropy,
            "\n".join("- " + i for i in issues) or "- No obvious patterns found.",
            "\n".join("- " + a for a in advice))
        return _ok("That password rates %s, about %.0f bits of entropy. Details are on screen; "
                   "I did not store it." % (rating, entropy), display=display, data=data)
    except Exception:
        return _fail("I could not rate that password. Try again; nothing was stored.")

# ---------------------------------------------------------------------- 0514
_B_WORDS = """amber anchor apple arrow atlas autumn bamboo beacon birch breeze bridge brook
candle canyon cedar cipher cliff clover cobalt comet coral crane crystal delta desert dolphin
ember falcon fern flint forest garnet glacier harbor hazel heron island ivory jasmine juniper
karma lagoon lantern laurel lemon lilac lotus magnet mango maple marble meadow meteor mint
mosaic nectar ocean olive onyx opal orchard otter pearl pebble pepper pine plume quartz quiver
raven reed ridge river robin ruby saffron sage sapphire scarlet sequoia shadow sierra silver
solar sparrow spruce summit sunset talon tempest thistle tiger topaz tundra velvet violet
walnut willow winter wren zephyr zinc""".split()

@skill(ability_id="0514", name="password_generator",
       description="Generate a strong random password or passphrase with the secrets module. Covers 0514.",
       triggers=["generate a strong password", "make me a passphrase", "new random password"],
       parameters=_b_schema({
           "length": {"type": "integer", "minimum": 12, "maximum": 64, "default": 20},
           "mode": {"type": "string", "enum": ["password", "passphrase"], "default": "password"},
           "word_count": {"type": "integer", "minimum": 4, "maximum": 10, "default": 6},
           "include_upper": {"type": "boolean", "default": True},
           "include_lower": {"type": "boolean", "default": True},
           "include_digits": {"type": "boolean", "default": True},
           "include_symbols": {"type": "boolean", "default": True},
           "separator": {"type": "string", "maxLength": 3, "default": "-"}}),
       permissions=["system"], risk="safe", idempotent=False)
def password_generator(params, ctx):
    try:
        if _b_s(params, "mode", "password") == "passphrase":
            count = _b_i(params, "word_count", 6, 4, 10)
            sep = _b_s(params, "separator", "-") or "-"
            words = [secrets.choice(_B_WORDS) for _ in range(count)]
            generated = sep.join(words) + sep + str(secrets.randbelow(90) + 10)
            bits = round(count * _b_log2(len(_B_WORDS)) + _b_log2(90), 1)
            kind = "%d-word passphrase" % count
        else:
            length = _b_i(params, "length", 20, 12, 64)
            sets = []
            if _b_bool(params, "include_lower"): sets.append(string.ascii_lowercase)
            if _b_bool(params, "include_upper"): sets.append(string.ascii_uppercase)
            if _b_bool(params, "include_digits"): sets.append(string.digits)
            if _b_bool(params, "include_symbols"): sets.append("!@#$%^&*()-_=+[]{};:,.?")
            if not sets:
                return _fail("Enable at least one character type (lower, upper, digits or symbols).")
            alphabet = "".join(sets)
            chars = [secrets.choice(s) for s in sets]
            chars += [secrets.choice(alphabet) for _ in range(max(0, length - len(chars)))]
            for i in range(len(chars) - 1, 0, -1):  # Fisher-Yates with CSPRNG
                j = secrets.randbelow(i + 1); chars[i], chars[j] = chars[j], chars[i]
            generated = "".join(chars[:length])
            bits = round(length * _b_log2(len(alphabet)), 1)
            kind = "%d-character password" % length
        return _ok("Generated a strong password, shown on screen. Save it in your password manager; "
                   "I will not store it.",
                   display="Generated %s (~%.0f bits):\n%s\nStore it in a password manager now; "
                           "it is not saved here." % (kind, bits, generated),
                   data={"generated": generated, "kind": kind, "entropy_bits_estimate": bits, "stored": False})
    except Exception:
        return _fail("Password generation failed. Nothing was stored; please try again.")

# ---------------------------------------------------------------- 0515/0557/0558
@skill(ability_id="0515", name="breach_check",
       description="Check breach exposure: password via Have I Been Pwned k-anonymity (only a 5-char hash prefix leaves this PC), email via HIBP API key, or a digital-footprint guide. Covers 0515, 0557, 0558.",
       triggers=["has my password been breached", "check my email in data breaches", "what does the web know about me"],
       parameters=_b_schema({
           "mode": {"type": "string", "enum": ["password", "email", "footprint"], "default": "password"},
           "password": {"type": "string", "description": "Checked via k-anonymity; never sent or stored."},
           "email": {"type": "string"}}),
       permissions=["system"], risk="safe", idempotent=True)
def breach_check(params, ctx):
    try:
        mode = _b_s(params, "mode", "password")
        if mode == "footprint":
            return _guide("Digital footprint review (0557/0558)", [
                "Search your name, email, phone and usernames in quotes on a search engine; check images too.",
                "Check haveibeenpwned.com for each email you use.",
                "Review old accounts: search your inbox for 'welcome', 'verify your account', 'sign up' to find forgotten signups, then delete unused ones.",
                "Google Account: myaccount.google.com > Data & privacy > 'Results about you' to request removal of exposed phone/address.",
                "Lock down social profiles to friends-only and remove public phone, school and workplace details.",
                "Data-broker opt-outs: ask me for the data removal guide (0559) for a template letter.",
                "Never pay a random site that claims it found your data; verify through the official breach site above."],
                data={"mode": "footprint"})
        if mode == "email":
            email = _b_s(params, "email")
            if not re.match(r"^[^@\s]+@[^@\s]+\.[^@\s]+$", email):
                return _fail("Give me a valid email address to check.")
            key = os.environ.get("HIBP_API_KEY", "").strip()
            if not key:
                return _needs_setup("Have I Been Pwned API key for email breach checks", [
                    "Go to haveibeenpwned.com/API/Key and subscribe for an API key (paid; the free website check at haveibeenpwned.com works without one).",
                    "On this PC open Settings > System > About > Advanced system settings > Environment Variables.",
                    "Add a user variable named HIBP_API_KEY with the key as its value. Do not paste the key in chat.",
                    "Restart Sunday, then ask me to check the email again.",
                    "Meanwhile, type the email directly at haveibeenpwned.com for an instant free result."])
            url = "https://haveibeenpwned.com/api/v3/breachedaccount/" + \
                  urllib.parse.quote(email, safe="") + "?truncateResponse=false"
            result = _https_get_json(url, headers={"hibp-api-key": key,
                                                   "User-Agent": "Sunday-Cybersecurity"})
            if result is None:
                return _guide("Could not confirm breach status for " + _b_mask_email(email), [
                    "The API returned no usable answer (this can mean no breaches, a rate limit, or a network problem), so I will not guess.",
                    "Check directly at haveibeenpwned.com, and verify the HIBP_API_KEY is still valid."],
                    data={"mode": "email", "email_masked": _b_mask_email(email), "confirmed": False})
            breaches = result if isinstance(result, list) else result.get("breaches", [])
            names = [b.get("Name") or b.get("Title") or "unknown" for b in breaches if isinstance(b, dict)]
            if not names:
                return _ok("No known breaches found for that email.",
                           display="No known breaches for %s. Keep unique passwords and 2FA on anyway."
                                   % _b_mask_email(email),
                           data={"mode": "email", "email_masked": _b_mask_email(email), "breaches": []})
            return _ok("That email appears in %d known breaches. Change reused passwords and enable 2FA."
                       % len(names),
                       display="%s appears in %d breaches: %s\nChange that password everywhere it was reused, enable 2FA, and watch for phishing using those details."
                               % (_b_mask_email(email), len(names), ", ".join(names[:30])),
                       data={"mode": "email", "email_masked": _b_mask_email(email), "breaches": names})
        pw = _b_p(params).get("password")
        if not isinstance(pw, str) or not pw:
            return _fail("Give me the password to check. Only the first 5 characters of its SHA-1 hash leave this PC; the password itself never does.")
        digest = hashlib.sha1(pw.encode("utf-8")).hexdigest().upper()
        prefix, suffix = digest[:5], digest[5:]
        try:
            req = urllib.request.Request("https://api.pwnedpasswords.com/range/" + prefix,
                                         headers={"User-Agent": "Sunday-Cybersecurity",
                                                  "Add-Padding": "true"})
            with urllib.request.urlopen(req, timeout=8) as resp:
                body = resp.read(512 * 1024).decode("utf-8", "ignore")
        except Exception:
            return _guide("Breach check could not reach the service", [
                "I could not reach api.pwnedpasswords.com (offline or blocked), so I cannot confirm either way.",
                "Retry when online. Do not type the password into random 'breach checker' websites; the k-anonymity method used here only sends a 5-character hash prefix."],
                data={"mode": "password", "confirmed": False})
        count = 0
        for line in body.splitlines():
            parts = line.strip().split(":")
            if len(parts) == 2 and parts[0].upper() == suffix:
                try: count = int(parts[1])
                except Exception: count = 1
                break
        if count:
            return _ok("That password has appeared in known breaches. Stop using it everywhere.",
                       display="This password appears %s times in known breach data. Change it on every site, make each replacement unique, and enable 2FA. The password itself was never sent; only a 5-character hash prefix left this PC."
                               % format(count, ","),
                       data={"mode": "password", "pwned_count": count})
        return _ok("That password was not found in known breach data. Still keep it unique per site.",
                   display="Not found in the Have I Been Pwned password corpus. That does not guarantee safety: keep it unique, long, and protected by 2FA.",
                   data={"mode": "password", "pwned_count": 0})
    except Exception:
        return _fail("Breach check failed safely. No password was sent or stored.")

# ------------------------------------------------------- 0517-0520/0539/0578
_B_ACCOUNT_GUIDES = {
    "two_factor": ("Two-factor coach (0517)", [
        "Prioritise: primary email first (it resets everything), then banking, Apple/Google/Microsoft ID, social accounts.",
        "Prefer an authenticator app (Microsoft/Google Authenticator, Authy) or a passkey/security key over SMS; SMS is better than nothing but vulnerable to SIM swap.",
        "Typical path: account Settings > Security > Two-step verification / 2FA > Authenticator app > scan QR > enter code.",
        "Save the recovery codes offline (see recovery_codes topic) before finishing setup.",
        "Revoke old sessions after enabling: Security > Devices/sessions > sign out others."]),
    "recovery_codes": ("Recovery code keeper (0518)", [
        "Generate recovery/backup codes in each account's Security settings after enabling 2FA.",
        "Store them offline: printed in a sealed envelope somewhere safe, or in your password manager's secure notes. Never in plain photos, chats or email drafts.",
        "Treat each code as single-use; regenerate the set if you use one or think they were seen.",
        "Keep at least two copies in different places (home + trusted family member) for email/banking accounts.",
        "Test your recovery path once: know which email/phone resets each critical account."]),
    "forgotten_accounts": ("Forgotten account audit (0519)", [
        "Search each inbox for: welcome, verify your account, confirm your email, your account, sign up.",
        "Check saved logins: Chrome/Edge Settings > Passwords, and your password manager's item list.",
        "Check 'Sign in with Google/Apple/Facebook': myaccount.google.com > Security > Third-party connections; revoke what you don't use.",
        "For each found account: log in, change to a unique password + 2FA if keeping it, or delete it (Settings > Delete account) and confirm by email.",
        "Old shopping/forum accounts still hold address/phone data, so deletion beats abandonment."]),
    "privacy_settings": ("Privacy settings audit (0520)", [
        "Social: profile friends-only, hide phone/email/friends list, review tagged-photo approval, limit past posts.",
        "Google: myaccount.google.com > Data & privacy > pause/delete Web & App Activity, Location History, YouTube History as you prefer; run Privacy Checkup.",
        "Phone: review app permissions for location, mic, camera, contacts; set location to 'while in use' or off.",
        "Ad personalisation: turn off in Google/Meta account ad settings; enable browser 'block third-party cookies'.",
        "Re-check after big app updates; defaults sometimes reset."]),
    "login_alerts": ("Login alert watcher (0539)", [
        "Enable 'alerts for unrecognised logins' in Google (Security > Recent security activity), Microsoft, Apple ID, Meta and your bank app.",
        "Turn on transaction alerts (SMS/app push) for every card/UPI debit, even small amounts.",
        "If an alert is not you: change the password from a clean device, revoke sessions, check recovery email/phone were not changed, then enable 2FA.",
        "Never approve a login prompt you did not start, even if it repeats (MFA fatigue attack); deny and change the password.",
        "Review active sessions monthly and sign out devices you no longer own."]),
    "password_rotation": ("Password rotation reminder (0578)", [
        "Modern guidance: do not rotate strong unique passwords on a fixed schedule; change immediately if breached, reused, shared, or typed into a suspicious site.",
        "Rotate now: any password reused across sites, shorter than 12 characters, or based on personal details.",
        "Email and banking first, then work, shopping and social accounts.",
        "Use generated 16+ character passwords in a password manager so rotation is painless.",
        "Set a 6-month reminder to review the manager's weak/reused report instead of blind rotation."]),
}

@skill(ability_id="0517", name="account_security_guide",
       description="Step-by-step account security guides: 2FA, recovery codes, forgotten accounts, privacy settings, login alerts, password rotation. Covers 0517, 0518, 0519, 0520, 0539, 0578.",
       triggers=["help me turn on two factor", "where do I keep recovery codes", "find my forgotten accounts", "privacy settings check"],
       parameters=_b_schema({"topic": {"type": "string", "enum": sorted(_B_ACCOUNT_GUIDES),
                                        "default": "two_factor"}}),
       permissions=["system"], risk="safe", idempotent=True)
def account_security_guide(params, ctx):
    topic = _b_s(params, "topic", "two_factor")
    title, steps = _B_ACCOUNT_GUIDES.get(topic, _B_ACCOUNT_GUIDES["two_factor"])
    return _guide(title, steps, data={"topic": topic if topic in _B_ACCOUNT_GUIDES else "two_factor"})

# ---------------------------------------------------------------- 0521-0523
@skill(ability_id="0521", name="app_permissions_audit",
       description="List Windows apps allowed camera/microphone/location via the CapabilityAccessManager registry, or give settings guidance. Covers 0521, 0522, 0523.",
       triggers=["which apps use my camera", "microphone permissions", "apps with location access"],
       parameters=_b_schema({"kind": {"type": "string",
                                       "enum": ["camera", "mic", "location", "all"], "default": "all"}}),
       permissions=["system"], risk="safe", idempotent=True)
def app_permissions_audit(params, ctx):
    try:
        kind = _b_s(params, "kind", "all")
        caps = {"camera": ("webcam", "ms-settings:privacy-webcam"),
                "mic": ("microphone", "ms-settings:privacy-microphone"),
                "location": ("location", "ms-settings:privacy-location")}
        wanted = list(caps) if kind == "all" else [kind if kind in caps else "camera"]
        if not _is_windows():
            return _guide("App permission audit", [
                "This registry check is Windows-only. On this system, review camera/mic/location in your OS privacy settings and revoke anything unfamiliar.",
                "Windows links for reference: ms-settings:privacy-webcam, ms-settings:privacy-microphone, ms-settings:privacy-location."],
                data={"kind": kind, "platform": platform.system()})
        base = r"HKCU\Software\Microsoft\Windows\CurrentVersion\CapabilityAccessManager\ConsentStore"
        report, any_ok = {}, False
        for name in wanted:
            cap, link = caps[name]
            rc, out = _run_allowlisted(["reg", "query", base + "\\" + cap, "/s"], timeout=15)
            apps = []
            if rc == 0 and out:
                any_ok = True
                current = None
                for line in out.splitlines():
                    line = line.strip()
                    if "ConsentStore" in line and "\\" in line:
                        tail = line.split(cap + "\\", 1)[-1] if (cap + "\\") in line else ""
                        current = tail.replace("#", "\\") if tail and "NonPackaged" not in tail else None
                        if "NonPackaged" in line:
                            current = line.split("NonPackaged\\", 1)[-1].replace("#", "\\")
                    elif current and re.search(r"\bValue\b.*REG_SZ\s+(Allow|Deny)", line):
                        apps.append({"app": current[:200],
                                     "access": re.search(r"(Allow|Deny)", line).group(1)})
                        current = None
            report[name] = {"settings_link": link, "apps": apps[:100]}
        if not any_ok:
            return _guide("App permission audit (manual check)", [
                "I could not read the Windows capability registry, so check manually:",
                "Camera: open ms-settings:privacy-webcam and review 'Let apps access your camera' plus the per-app list.",
                "Microphone: ms-settings:privacy-microphone. Location: ms-settings:privacy-location.",
                "Turn off anything you don't recognise; browsers and meeting apps usually need mic/camera only while in use."],
                data={"kind": kind, "report": report})
        lines = []
        for name in wanted:
            allowed = [a["app"] for a in report[name]["apps"] if a["access"] == "Allow"]
            lines.append("%s: %d allowed%s" % (name, len(allowed),
                         (" - " + ", ".join(allowed[:15])) if allowed else ""))
        return _ok("Permission audit done. " + "; ".join(lines) + ".",
                   display="\n".join(lines) + "\n\nNote (0522/0523): this is a point-in-time audit, not a live webcam/mic guard. "
                   "Windows shows a camera/mic icon in the taskbar while in use; revoke access via the ms-settings links in the data if anything looks wrong.",
                   data={"kind": kind, "report": report, "live_monitoring": False})
    except Exception:
        return _guide("App permission audit (manual check)", [
            "Open ms-settings:privacy-webcam, ms-settings:privacy-microphone and ms-settings:privacy-location.",
            "Review each per-app list and turn off anything unfamiliar."])

# ------------------------------------------------------- 0524-0526/0597/0598
_B_BRANDS = {"paypal": "paypal.com", "amazon": "amazon.com", "microsoft": "microsoft.com",
             "apple": "apple.com", "google": "google.com", "facebook": "facebook.com",
             "instagram": "instagram.com", "whatsapp": "whatsapp.com", "netflix": "netflix.com",
             "hdfcbank": "hdfcbank.com", "icicibank": "icicibank.com", "axisbank": "axisbank.com",
             "onlinesbi": "onlinesbi.sbi", "paytm": "paytm.com", "phonepe": "phonepe.com",
             "flipkart": "flipkart.com", "linkedin": "linkedin.com", "telegram": "telegram.org"}

@skill(ability_id="0524", name="phishing_check",
       description="Heuristic phishing/scam check of a message and/or URL (lookalike domains, IP hosts, @ trick, punycode, urgency/OTP phrases). Never fetches the URL. Covers 0524, 0525, 0526, 0597, 0598.",
       triggers=["is this link safe", "check this scam message", "fake website check", "is this call a scam"],
       parameters=_b_schema({"text": {"type": "string"}, "url": {"type": "string"}}),
       permissions=["system"], risk="safe", idempotent=True)
def phishing_check(params, ctx):
    try:
        text, url = _b_s(params, "text"), _b_s(params, "url")
        if not text and not url:
            return _fail("Paste the suspicious message or link. I analyse it locally and never open the link.")
        urls = ([url] if url else []) + re.findall(r"https?://[^\s<>'\")]+|www\.[^\s<>'\")]+", text)
        reasons, score = [], 0
        def flag(points, why):
            nonlocal score
            score += points; reasons.append(why)
        for raw in list(dict.fromkeys(urls))[:5]:
            candidate = raw if "://" in raw else "https://" + raw
            try:
                parsed = urllib.parse.urlparse(candidate)
                host = (parsed.hostname or "").lower()
            except Exception:
                flag(20, "Link could not be parsed cleanly: " + raw[:80]); continue
            if parsed.scheme != "https":
                flag(15, "Link is not HTTPS (%s)." % (parsed.scheme or "no scheme"))
            if "@" in candidate.split("://", 1)[-1].split("/", 1)[0]:
                flag(35, "@ trick: text before @ is decoration; the real site is after it (%s)." % host)
            if re.match(r"^\d{1,3}(\.\d{1,3}){3}$", host):
                flag(35, "Host is a raw IP address (%s); banks/shops use named domains." % host)
            if "xn--" in host:
                flag(30, "Punycode host (%s) can disguise lookalike letters." % host)
            if host.count(".") >= 4:
                flag(10, "Many subdomains (%s) can hide the real domain at the end." % host)
            if parsed.port and parsed.port not in (80, 443):
                flag(10, "Unusual port %d in the link." % parsed.port)
            if re.search(r"%(25)?(2e|2f|40)", candidate.lower()):
                flag(10, "Encoded characters in the link hide its true destination.")
            if host in ("bit.ly", "tinyurl.com", "t.co", "goo.gl", "rb.gy", "cutt.ly"):
                flag(15, "URL shortener (%s) hides the final destination." % host)
            labels = [l for l in host.split(".") if l]
            registrable = ".".join(labels[-2:]) if len(labels) >= 2 else host
            core = labels[-2] if len(labels) >= 2 else host
            for brand, real in _B_BRANDS.items():
                if registrable == real or host.endswith("." + real):
                    break
                if brand in host.replace("-", "") or brand in (parsed.path or "").lower():
                    flag(35, "'%s' appears in the link but the real domain is %s, not %s." % (brand, registrable, real)); break
                if 0 < _b_lev(core, brand) <= 2 and len(core) >= 5:
                    flag(35, "Domain '%s' is a lookalike of %s (real: %s)." % (registrable, brand, real)); break
            if labels and labels[-1] in ("zip", "mov", "top", "xyz", "click", "loan", "work", "gq", "tk"):
                flag(10, "Suspicious top-level domain .%s, common in throwaway scam sites." % labels[-1])
        low = text.lower()
        phrase_checks = [
            (r"(\b(otp|one[- ]time password|verification code)\b.*\b(share|tell|send|give)\b|"
             r"\b(share|tell|send|give)\b.{0,20}\b(otp|one[- ]time password|verification code)\b)", 35,
             "Asks you to share an OTP/code. No bank or company ever needs it."),
            (r"\b(account|card|upi|sim).{0,25}(blocked|suspended|frozen|deactivated|will be closed)\b", 25,
             "Threatens account/card blockage to rush you."),
            (r"\b(kyc|pan|aadhaar).{0,30}(update|verify|expire|pending|immediately)\b", 25,
             "KYC/PAN/Aadhaar update pressure, a classic Indian bank-scam script."),
            (r"\b(urgent|immediately|within \d+ (hours|minutes)|last chance|act now|expire[sd]? today)\b", 15,
             "Urgency pressure so you act before thinking."),
            (r"\b(you (have )?won|prize|lottery|lucky draw|free iphone|gift card)\b", 25,
             "Prize/lottery bait."),
            (r"\b(pay|transfer|send).{0,30}(processing fee|customs|release fee|advance|deposit)\b", 25,
             "Asks for an upfront fee to release money/a parcel."),
            (r"\b(anydesk|teamviewer|screen ?share|install this app|apk)\b", 30,
             "Remote-access app / APK install request: lets scammers control your phone."),
            (r"\b(crypto|bitcoin|investment).{0,30}(double|guaranteed|profit|return)\b", 20,
             "Guaranteed crypto/investment returns."),
            (r"\b(police|cbi|customs|income tax|arrest warrant|legal action)\b", 20,
             "Authority impersonation / arrest threat (0597 fake-call script)."),
            (r"\b(dear customer|dear user|valued customer)\b", 5,
             "Generic greeting instead of your name."),
        ]
        for pattern, points, why in phrase_checks:
            if re.search(pattern, low):
                flag(points, why)
        score = min(100, score)
        verdict = ("high risk: treat as phishing/scam" if score >= 50 else
                   "suspicious: verify through official channels" if score >= 25 else
                   "no strong scam signals, but stay cautious")
        deepfake = ["Video/voice (0598): watch for lip-sync lag, unnatural blinking/skin, robotic or too-perfect voice, and refusal to answer unexpected questions.",
                    "Agree a family code word for money emergencies; verify by calling the person's known number yourself.",
                    "Impersonation calls (0597): real banks/police never ask for OTP, PIN, AnyDesk, or transfers to a 'safe account'. Hang up and dial the official number."]
        data = {"score": score, "verdict": verdict, "reasons": reasons,
                "urls_checked": urls[:5], "fetched_url": False, "impersonation_signs": deepfake}
        display = "Verdict: %s (score %d/100). I did not open any link.\n%s\nSafe move: don't click/reply; open the official app or type the known website yourself, or call the number on your card." % (
            verdict, score, "\n".join("- " + r for r in reasons) or "- No heuristic red flags found. Heuristics cannot prove a message is genuine.")
        return _ok("Phishing check: %s, score %d out of 100. Reasons are on screen; I did not open the link."
                   % (verdict, score), display=display, data=data)
    except Exception:
        return _fail("Phishing check failed. Do not click the link; verify via the official app/number instead.")

# ------------------------------------------------------- 0527/0551/0553/0591
@skill(ability_id="0527", name="download_safety_check",
       description="Check a downloaded file: SHA-256 (optional expected hash), extension vs magic mismatch, Office macro markers, removable-drive note. Covers 0527, 0551, 0553, 0591.",
       triggers=["scan this download", "verify this file hash", "does this document have macros", "check this usb file"],
       parameters=_b_schema({
           "path": {"type": "string"},
           "expected_sha256": {"type": "string", "description": "Official SHA-256 from the publisher, if known."}},
           ["path"]),
       permissions=["system"], risk="safe", idempotent=True)
def download_safety_check(params, ctx):
    try:
        raw = _b_s(params, "path")
        path = _scoped_path(ctx, raw) if raw else None
        if path is None:
            return _fail("That path is outside the allowed folders or is a protected credential file, so I won't inspect it.")
        if not path.is_file():
            return _fail("No file found at that path.")
        digest, size = _b_hash_file(path)
        with open(path, "rb") as fh:
            magic = _b_magic(fh.read(16))
        name, ext = path.name.lower(), path.suffix.lower().lstrip(".")
        reasons, risk = [], 0
        expected = _b_s(params, "expected_sha256").lower()
        hash_match = None
        if expected:
            if not re.fullmatch(r"[0-9a-f]{64}", expected):
                reasons.append("Expected hash is not a valid 64-char SHA-256; ignored.")
            else:
                hash_match = (digest == expected)
                if not hash_match:
                    risk += 60; reasons.append("SHA-256 does NOT match the expected official hash. Do not run it; re-download from the official source.")
                else:
                    reasons.append("SHA-256 matches the expected official hash.")
        ext_magic = {"exe": "windows-executable", "dll": "windows-executable", "msi": "ole-office",
                     "pdf": "pdf", "png": "png", "jpg": "jpeg", "jpeg": "jpeg", "gif": "gif",
                     "zip": "zip-container", "docx": "zip-container", "xlsx": "zip-container",
                     "pptx": "zip-container", "docm": "zip-container", "xlsm": "zip-container",
                     "jar": "zip-container", "apk": "zip-container", "rar": "rar", "7z": "7z",
                     "gz": "gzip", "doc": "ole-office", "xls": "ole-office"}
        if ext in ext_magic and magic != "unknown" and ext_magic[ext] != magic:
            risk += 50; reasons.append("Extension .%s but content looks like %s: disguised file." % (ext, magic))
        if magic in ("windows-executable", "linux-executable") and ext not in ("exe", "dll", "com", "scr"):
            risk += 50; reasons.append("Executable content hidden behind a .%s name." % (ext or "no-extension"))
        if re.search(r"\.(pdf|jpg|jpeg|png|doc|docx|txt|xlsx)\.(exe|scr|bat|cmd|js|vbs|ps1|jar|msi)$", name):
            risk += 40; reasons.append("Double extension trick (e.g. invoice.pdf.exe).")
        if ext in ("exe", "msi", "bat", "cmd", "ps1", "vbs", "js", "jar", "scr", "com", "hta"):
            risk += 20; reasons.append(".%s files can run code; only open if you expected it from a trusted publisher." % ext)
        macros = []
        if ext in ("docm", "xlsm", "pptm", "doc", "xls", "docx", "xlsx", "pptx"):
            macros = _b_contains(path, [b"vbaProject.bin", b"vbaProject", b"word/vba", b"xl/vba", b"macros/"])
            if macros or ext.endswith("m"):
                risk += 40; reasons.append("Office macro markers found (%s). Macros can run code; keep macros disabled and verify the sender." % (", ".join(m.decode() for m in macros) or "macro-enabled extension"))
        drive_note = None
        if _is_windows():
            drive = str(path)[:2].upper()
            system_drive = (os.environ.get("SystemDrive") or "C:").upper()
            if drive and drive != system_drive:
                drive_note = ("File is on drive %s, not the system drive %s: it may be USB/removable (0553). "
                              "Scan removable media with Defender before opening files, and never run programs straight from unknown USB sticks." % (drive, system_drive))
                reasons.append(drive_note)
        verdict = ("do not open" if risk >= 50 else "open with caution" if risk >= 20 else
                   "no obvious danger signs (not a guarantee)")
        data = {"path": str(path), "size_bytes": size, "sha256": digest, "hash_match": hash_match,
                "extension": ext, "content_type_guess": magic, "macro_markers": [m.decode() for m in macros],
                "risk_score": min(100, risk), "verdict": verdict, "reasons": reasons,
                "removable_drive_note": drive_note}
        display = "%s (%s bytes)\nSHA-256: %s\nVerdict: %s\n%s\nTip: right-click > Scan with Microsoft Defender for an antivirus verdict; this check is structural, not a full AV scan." % (
            path.name, format(size, ","), digest, verdict,
            "\n".join("- " + r for r in reasons) or "- Type matches its extension; no macro or disguise markers.")
        return _ok("Download check for %s: %s. Hash and reasons are on screen." % (path.name, verdict),
                   display=display, data=data)
    except Exception:
        return _fail("Download check failed. Treat the file as untrusted until Defender scans it.")

# ---------------------------------------------------------------------- 0528
@skill(ability_id="0528", name="email_header_analyze",
       description="Analyse pasted email headers: From/Reply-To/Return-Path alignment, SPF/DKIM/DMARC results, Received chain. Covers 0528.",
       triggers=["analyse these email headers", "where did this email really come from"],
       parameters=_b_schema({"headers": {"type": "string"}}, ["headers"]),
       permissions=["system"], risk="safe", idempotent=True)
def email_header_analyze(params, ctx):
    try:
        raw = _b_p(params).get("headers")
        if not isinstance(raw, str) or ":" not in raw:
            return _fail("Paste the full email headers (in Gmail: three dots > Show original; Outlook: File > Properties > Internet headers).")
        unfolded = re.sub(r"\r?\n[ \t]+", " ", raw[:200000])
        fields = {}
        for line in unfolded.splitlines():
            m = re.match(r"^([A-Za-z][A-Za-z0-9-]*):\s*(.*)$", line)
            if m:
                fields.setdefault(m.group(1).lower(), []).append(m.group(2).strip())
        def first(name):
            return fields.get(name, [""])[0]
        from_v, reply_v, return_v = first("from"), first("reply-to"), first("return-path")
        auth = " ".join(fields.get("authentication-results", []) + fields.get("received-spf", [])).lower()
        checks = {}
        for mech in ("spf", "dkim", "dmarc"):
            m = re.search(mech + r"\s*=\s*([a-z]+)", auth)
            checks[mech] = m.group(1) if m else "not shown"
        received = fields.get("received", [])
        domains = {"from": _b_domain_of(from_v), "reply_to": _b_domain_of(reply_v),
                   "return_path": _b_domain_of(return_v)}
        dkim_m = re.search(r"\bd=([A-Za-z0-9.-]+)", first("dkim-signature"))
        domains["dkim_d"] = dkim_m.group(1).lower() if dkim_m else ""
        findings = []
        for mech, val in checks.items():
            if val in ("fail", "softfail", "none", "neutral"):
                findings.append("%s = %s: sender authentication did not cleanly pass." % (mech.upper(), val))
            elif val == "pass":
                findings.append("%s = pass." % mech.upper())
            else:
                findings.append("%s result not shown in these headers." % mech.upper())
        if domains["reply_to"] and domains["from"] and domains["reply_to"] != domains["from"]:
            findings.append("Reply-To domain (%s) differs from From domain (%s): replies go elsewhere, a phishing/BEC sign."
                            % (domains["reply_to"], domains["from"]))
        if domains["return_path"] and domains["from"] and domains["return_path"] != domains["from"]:
            findings.append("Return-Path domain (%s) differs from From (%s). Legitimate for mailing lists, suspicious for bank/HR mail."
                            % (domains["return_path"], domains["from"]))
        display_name = from_v.split("<")[0].strip().strip('"')
        if "@" in display_name and _b_domain_of(display_name) not in ("", domains["from"]):
            findings.append("Display name contains a different email address than the real From: impersonation trick.")
        for brand, real in _B_BRANDS.items():
            if brand in display_name.lower().replace(" ", "") and domains["from"] and \
                    domains["from"] != real and not domains["from"].endswith("." + real):
                findings.append("Display name claims '%s' but the sending domain is %s, not %s." % (brand, domains["from"], real))
                break
        if not received:
            findings.append("No Received chain found: these may be partial headers.")
        data = {"from_masked": _b_mask_email(re.search(r"[\w.+-]+@[\w.-]+", from_v).group(0)) if "@" in from_v else "",
                "domains": domains, "authentication": checks,
                "received_hops": len(received), "subject_present": bool(first("subject")),
                "findings": findings}
        display = "From domain: %s | Reply-To: %s | Return-Path: %s\nSPF %s, DKIM %s, DMARC %s | Received hops: %d\n%s" % (
            domains["from"] or "?", domains["reply_to"] or "(same/none)", domains["return_path"] or "?",
            checks["spf"], checks["dkim"], checks["dmarc"], len(received),
            "\n".join("- " + f for f in findings))
        return _ok("Header analysis done: SPF %s, DKIM %s, DMARC %s, %d received hops. Findings are on screen."
                   % (checks["spf"], checks["dkim"], checks["dmarc"], len(received)),
                   display=display, data=data)
    except Exception:
        return _fail("I could not parse those headers. Paste the full original headers and try again.")

# ---------------------------------------------------------------- 0529/0589/0590
@skill(ability_id="0529", name="attachment_safety",
       description="Inspect an attachment/script WITHOUT executing it: type, macro and script red flags, plain-English explanation and sandbox guidance. Covers 0529, 0589, 0590.",
       triggers=["is this attachment safe", "explain this script before running", "sandbox this file"],
       parameters=_b_schema({"path": {"type": "string"}}, ["path"]),
       permissions=["system"], risk="safe", idempotent=True)
def attachment_safety(params, ctx):
    try:
        raw = _b_s(params, "path")
        path = _scoped_path(ctx, raw) if raw else None
        if path is None:
            return _fail("That path is outside the allowed folders or is a protected credential file, so I won't inspect it.")
        if not path.is_file():
            return _fail("No file found at that path.")
        size = path.stat().st_size
        with open(path, "rb") as fh:
            sample = fh.read(512 * 1024)
        magic = _b_magic(sample[:16])
        ext = path.suffix.lower().lstrip(".")
        text = sample.decode("utf-8", "ignore")
        flags = []
        patterns = [
            (r"powershell|pwsh|invoke-expression|\biex\b|invoke-webrequest|downloadstring", "PowerShell / download-and-run behaviour"),
            (r"\bcurl\b|\bwget\b|bitsadmin|certutil\s+.*(-urlcache|-decode)", "Downloads or decodes a payload from the internet"),
            (r"\beval\s*\(|\bexec\s*\(|os\.system|subprocess|shell\s*=\s*true|child_process", "Runs arbitrary commands/code"),
            (r"mshta|rundll32|regsvr32|wscript|cscript|msiexec\s+/i\s+http", "Abuses trusted Windows tools (living-off-the-land)"),
            (r"autoopen|document_open|workbook_open|vbaProject", "Office macro that can auto-run on open"),
            (r"frombase64string|base64\s+-d|atob\s*\(", "Decodes hidden Base64 content"),
            (r"rm\s+-rf|del\s+/[sq]|format\s+[a-z]:|vssadmin.*delete.*shadow", "Destructive delete / shadow-copy removal (ransomware sign)"),
            (r"hkey_|reg\s+add|schtasks\s+/create|startup", "Persistence: registry/scheduled-task/startup changes"),
            (r"chmod\s+\+x|/dev/tcp/|nc\s+-[el]|reverse shell", "Makes files executable or opens a reverse shell"),
        ]
        for pattern, why in patterns:
            if re.search(pattern, text, re.I):
                flags.append(why)
        if re.search(r"[A-Za-z0-9+/=]{200,}", text):
            flags.append("Very long Base64-looking blob: hidden payload is likely")
        if ext in ("docm", "xlsm", "pptm") or _b_contains(path, [b"vbaProject.bin"]):
            if "Office macro that can auto-run on open" not in flags:
                flags.append("Office macro content present")
        executable = magic in ("windows-executable", "linux-executable") or ext in (
            "exe", "dll", "msi", "bat", "cmd", "ps1", "vbs", "js", "jar", "scr", "hta", "sh", "py")
        risk = min(100, len(flags) * 25 + (20 if executable else 0))
        verdict = ("do not open/run" if risk >= 50 else "risky: sandbox first" if risk >= 20 else
                   "no script red flags found (not a guarantee)")
        sandbox = ["I inspected it statically only; nothing was executed (0529/0589/0590).",
                   "Safest: delete it if unexpected. Otherwise right-click > Scan with Microsoft Defender.",
                   "To observe behaviour: Windows Sandbox (Pro/Enterprise: enable 'Windows Sandbox' feature) or a disposable VM with no shared folders/network, then copy the file in.",
                   "VirusTotal can check the hash, but uploading shares the file publicly: prefer hash lookup for private documents.",
                   "Never enable Office macros for an unexpected attachment, however official it looks."]
        data = {"path": str(path), "size_bytes": size, "extension": ext, "content_type_guess": magic,
                "red_flags": flags, "risk_score": risk, "verdict": verdict,
                "executed": False, "sandbox_guidance": sandbox}
        display = "%s: %s (risk %d/100). Nothing was executed.\n%s\n%s" % (
            path.name, verdict, risk,
            "\n".join("- " + f for f in flags) or "- No known script/macro red flags in the inspected content.",
            "\n".join("- " + s for s in sandbox))
        return _ok("Attachment check for %s: %s. I did not run it; explanation and sandbox steps are on screen."
                   % (path.name, verdict), display=display, data=data)
    except Exception:
        return _fail("Attachment inspection failed. Do not open it; scan it with Defender instead.")

# ------------------------------------------------------- 0530/0579/0580/0581
def _b_fernet(passphrase, salt):
    mod = __import__("cryptography.fernet", fromlist=["Fernet", "InvalidToken"])
    key_raw = hashlib.pbkdf2_hmac("sha256", passphrase.encode("utf-8"), salt, 600000, dklen=32)
    return mod.Fernet(_b_b64url(key_raw)), mod.InvalidToken

@skill(ability_id="0530", name="file_encryption_helper",
       description="Encrypt/decrypt a file or secure note, encrypt a message, or get secure-sharing guidance (Fernet + PBKDF2, passphrase never echoed). Covers 0530, 0579, 0580, 0581.",
       triggers=["encrypt this file", "decrypt my file", "keep a secure note", "encrypt this message", "share a file securely"],
       parameters=_b_schema({
           "mode": {"type": "string",
                    "enum": ["encrypt_file", "decrypt_file", "secure_note", "share_guide", "message_encrypt"],
                    "default": "share_guide"},
           "path": {"type": "string"},
           "passphrase": {"type": "string", "description": "Never echoed or stored; losing it means losing the data."},
           "text": {"type": "string", "description": "Note/message text for secure_note or message_encrypt."}}),
       permissions=["system"], risk="confirm", idempotent=False)
def file_encryption_helper(params, ctx):
    try:
        mode = _b_s(params, "mode", "share_guide")
        if mode == "share_guide":
            return _guide("Secure file sharing (0580)", [
                "Encrypt the file first (mode encrypt_file), then send the .sundayenc file by any channel.",
                "Send the passphrase through a different channel (a call), never in the same message/email.",
                "For expiring links use a reputable service (e.g. Proton Drive, Firefox Send alternatives, or your cloud drive's expiring, password-protected link) and set the shortest expiry.",
                "Verify the recipient's identity before sending; confirm receipt, then delete the shared copy.",
                "Remember: once someone decrypts it, you cannot control further copies."],
                data={"mode": mode})
        passphrase = _b_p(params).get("passphrase")
        if not isinstance(passphrase, str) or len(passphrase) < 10:
            return _fail("Use a passphrase of at least 10 characters (a long phrase is best). It is never echoed or stored, and there is no recovery if you forget it.")
        try:
            probe_salt = secrets.token_bytes(16)
            _b_fernet(passphrase, probe_salt)
        except Exception:
            return _needs_setup("Python 'cryptography' package for encryption", [
                "Open a terminal on this PC.",
                "Run: python -m pip install cryptography",
                "Restart Sunday, then ask me to encrypt again.",
                "Until then, use Windows BitLocker/Encrypted File System or a password-protected 7-Zip archive (AES-256) for sensitive files."])
        if mode == "message_encrypt":
            text = _b_p(params).get("text")
            if not isinstance(text, str) or not text:
                return _fail("Give me the message text to encrypt.")
            salt = secrets.token_bytes(16)
            fernet, _ = _b_fernet(passphrase, salt)
            token = fernet.encrypt(text.encode("utf-8")).decode("ascii")
            blob = "SUNDAYMSG1.%s.%s" % (salt.hex(), token)
            return _ok("Message encrypted and shown on screen. Send the passphrase separately; I stored neither.",
                       display="Encrypted message (0581):\n%s\nShare the passphrase via a different channel. To decrypt, the recipient needs Sunday/a Fernet tool plus the passphrase." % blob,
                       data={"mode": mode, "encrypted_message": blob, "stored": False})
        if mode == "secure_note":
            text = _b_p(params).get("text")
            if not isinstance(text, str) or not text:
                return _fail("Give me the note text to store encrypted.")
            folder = _storage(ctx) / "secure_notes"
            folder.mkdir(parents=True, exist_ok=True)
            stamp = datetime.datetime.now().strftime("%Y%m%d-%H%M%S")
            out = folder / ("note-%s.sundayenc" % stamp)
            if out.exists():
                out = folder / ("note-%s-%s.sundayenc" % (stamp, secrets.token_hex(3)))
            salt = secrets.token_bytes(16)
            fernet, _ = _b_fernet(passphrase, salt)
            out.write_bytes(b"SUNDAYENC1\n" + salt + fernet.encrypt(text.encode("utf-8")))
            return _ok("Secure note saved encrypted. Without the passphrase it cannot be read, including by me.",
                       display="Encrypted note saved to %s (0579). Keep the passphrase in your password manager." % out,
                       data={"mode": mode, "output_path": str(out)})
        raw = _b_s(params, "path")
        path = _scoped_path(ctx, raw) if raw else None
        if path is None or not path.is_file():
            return _fail("That file is missing, outside the allowed folders, or a protected credential file.")
        if path.stat().st_size > 50 * 1024 * 1024:
            return _fail("File is over 50 MB; use BitLocker or 7-Zip AES-256 for large files instead.")
        if mode == "encrypt_file":
            out = path.with_name(path.name + ".sundayenc")
            if _scoped_path(ctx, str(out)) is None:
                return _fail("The output location is not in an allowed folder.")
            if out.exists():
                return _fail("Output already exists (%s); I won't overwrite it. Rename or move it first." % out.name)
            salt = secrets.token_bytes(16)
            fernet, _ = _b_fernet(passphrase, salt)
            out.write_bytes(b"SUNDAYENC1\n" + salt + fernet.encrypt(path.read_bytes()))
            return _ok("File encrypted to %s. The original is untouched; delete it securely only after testing decryption." % out.name,
                       display="Encrypted: %s\nOriginal kept. Test decrypt_file once, store the passphrase in your password manager, then securely delete the plaintext if needed." % out,
                       data={"mode": mode, "output_path": str(out), "original_kept": True})
        if mode == "decrypt_file":
            blob = path.read_bytes()
            if not blob.startswith(b"SUNDAYENC1\n") or len(blob) < 27:
                return _fail("That is not a Sunday-encrypted (.sundayenc) file.")
            salt, token = blob[11:27], blob[27:]
            fernet, invalid = _b_fernet(passphrase, salt)
            try:
                plain = fernet.decrypt(token)
            except invalid:
                return _fail("Decryption failed: wrong passphrase or the file is corrupted/tampered with. Nothing was written.")
            base = path.name[:-len(".sundayenc")] if path.name.endswith(".sundayenc") else path.name + ".decrypted"
            out = path.with_name(base)
            if out.exists():
                out = path.with_name(base + ".decrypted")
            if out.exists() or _scoped_path(ctx, str(out)) is None:
                return _fail("Decrypted output would overwrite an existing file; move it first.")
            out.write_bytes(plain)
            return _ok("File decrypted to %s." % out.name,
                       display="Decrypted: %s\nThe encrypted copy is kept; securely delete the plaintext when finished." % out,
                       data={"mode": mode, "output_path": str(out)})
        return _fail("Unknown encryption mode.")
    except Exception:
        return _fail("Encryption helper failed safely. No passphrase was echoed or stored.")

# ---------------------------------------------------------------------- 0531
@skill(ability_id="0531", name="secure_delete",
       description="Permanently overwrite (1-3 random passes) then delete one scoped file. Refuses folders, credential files and files over 500 MB. Covers 0531.",
       triggers=["securely delete this file", "permanently erase this file"],
       parameters=_b_schema({
           "path": {"type": "string"},
           "passes": {"type": "integer", "minimum": 1, "maximum": 3, "default": 1}},
           ["path"]),
       permissions=["system"], risk="dangerous", idempotent=False)
def secure_delete(params, ctx):
    try:
        raw = _b_s(params, "path")
        path = _scoped_path(ctx, raw) if raw else None
        if path is None:
            return _fail("That path is outside the allowed folders or is a protected credential file, so I won't delete it.")
        if path.is_dir() or not path.is_file():
            return _fail("Secure delete works on a single file, not a folder or missing path.")
        if path.is_symlink():
            return _fail("That is a symbolic link; delete the real target explicitly if you mean it.")
        size = path.stat().st_size
        if size > 500 * 1024 * 1024:
            return _fail("File is over 500 MB; I won't overwrite something that large. Delete it normally and empty the Recycle Bin, or use a dedicated wipe tool.")
        passes = _b_i(params, "passes", 1, 1, 3)
        for _ in range(passes):
            with open(path, "r+b") as fh:
                remaining = size
                while remaining > 0:
                    block = secrets.token_bytes(min(1024 * 1024, remaining))
                    fh.write(block); remaining -= len(block)
                fh.flush(); os.fsync(fh.fileno())
        renamed = path.with_name(".sunday-wipe-" + secrets.token_hex(8))
        try:
            path.rename(renamed)
            renamed.unlink()
        except Exception:
            path.unlink()
        caveat = ("Note: on SSDs, wear-levelling means overwriting cannot guarantee every old cell is erased; "
                  "full-disk encryption (BitLocker) plus deleting the key is stronger. Cloud-synced copies "
                  "(OneDrive/Google Drive) and backups must be deleted separately.")
        return _ok("Securely deleted %s with %d overwrite pass(es). %s" % (path.name, passes, caveat),
                   display="Deleted %s (%s bytes, %d pass(es)).\n%s" % (path.name, format(size, ","), passes, caveat),
                   data={"deleted": str(path), "size_bytes": size, "passes": passes})
    except Exception:
        return _fail("Secure delete failed; the file may still exist. Check it manually before assuming it is gone.")

# ---------------------------------------------------------------- 0554-0556
_B_FAMILY = {
    "parental": ("Parental controls (0554)", [
        "Windows: Settings > Accounts > Family (or family.microsoft.com) > add child account > set content filters, app/game limits and activity reports.",
        "Android: Google Family Link app; iPhone/iPad: Settings > Screen Time > Family.",
        "Router: enable family DNS filtering (e.g. Cloudflare for Families 1.1.1.3 / 1.0.0.3) for whole-home filtering.",
        "YouTube: turn on Restricted Mode / use YouTube Kids for younger children.",
        "Agree rules together and review reports weekly; controls work best with conversation, not secrecy."],
        ["ms-settings:family-group", "https://family.microsoft.com"]),
    "screen_time": ("Screen time limits (0555)", [
        "Windows Family: family.microsoft.com > child > Screen time > set daily limits and bedtime per device.",
        "Android Family Link: set daily limit, bedtime and app limits; iOS Screen Time: Downtime + App Limits.",
        "Keep devices out of bedrooms overnight; charge in a common area.",
        "Use app timers for games/social apps rather than only a total limit.",
        "Review weekly screen-time reports together and adjust."],
        ["ms-settings:family-group", "https://family.microsoft.com"]),
    "safe_search": ("Safe search enforcement (0556)", [
        "Google: google.com/safesearch > turn on SafeSearch and lock it with the supervising account where available.",
        "Bing: bing.com > Settings > SafeSearch = Strict. DuckDuckGo: Settings > Safe Search = Strict.",
        "Family Link / Microsoft Family content filters can force SafeSearch on child accounts.",
        "Router DNS: Cloudflare for Families (1.1.1.3) blocks adult/malware domains network-wide.",
        "Test afterwards with an adult search term on the child's account/device."],
        ["https://www.google.com/safesearch", "ms-settings:family-group"]),
}

@skill(ability_id="0554", name="family_safety_guide",
       description="Family safety guides: parental controls, screen time, safe search, with settings links. Covers 0554, 0555, 0556.",
       triggers=["set up parental controls", "limit screen time for kids", "turn on safe search"],
       parameters=_b_schema({"topic": {"type": "string", "enum": sorted(_B_FAMILY),
                                        "default": "parental"}}),
       permissions=["system"], risk="safe", idempotent=True)
def family_safety_guide(params, ctx):
    topic = _b_s(params, "topic", "parental")
    title, steps, links = _B_FAMILY.get(topic, _B_FAMILY["parental"])
    return _guide(title, steps + ["Links: " + ", ".join(links)],
                  data={"topic": topic if topic in _B_FAMILY else "parental", "links": links})

# ---------------------------------------------------------------- 0560-0562
@skill(ability_id="0560", name="privacy_cleanup",
       description="Privacy cleanup guidance and report: clear-cookies steps, tracker blocking, privacy report. Non-destructive: never deletes browser data silently. Covers 0560, 0561, 0562.",
       triggers=["clear tracking cookies", "block web trackers", "privacy report"],
       parameters=_b_schema({"mode": {"type": "string",
                                       "enum": ["clear_cookies_guide", "tracker_blocking", "privacy_report"],
                                       "default": "privacy_report"}}),
       permissions=["system"], risk="confirm", idempotent=True)
def privacy_cleanup(params, ctx):
    try:
        mode = _b_s(params, "mode", "privacy_report")
        note = "This handler is non-destructive: it deletes nothing. You stay in control of any deletion."
        if mode == "clear_cookies_guide":
            return _guide("Clear tracking cookies (0560)", [
                note,
                "Chrome: Settings > Privacy and security > Third-party cookies > Block third-party cookies; then 'See all site data' to delete specific sites (clearing all signs you out everywhere).",
                "Edge: Settings > Privacy, search, and services > Tracking prevention = Strict; Cookies > Block third-party cookies.",
                "Firefox: Settings > Privacy & Security > Enhanced Tracking Protection = Strict; Cookies and Site Data > Manage Data.",
                "Prefer blocking third-party cookies + deleting site data for trackers over wiping everything monthly.",
                "After clearing, expect to log in again; make sure passwords are in your password manager first."],
                data={"mode": mode, "deleted_anything": False})
        if mode == "tracker_blocking":
            return _guide("Tracker blocking (0561)", [
                note,
                "Browser: enable Strict tracking prevention (Edge/Firefox) or block third-party cookies (Chrome).",
                "Consider a reputable content blocker (uBlock Origin) from the official extension store; check its permissions and publisher.",
                "DNS filtering: Cloudflare 1.1.1.2 (malware) or 1.1.1.3 (malware + adult) in router/Windows DNS settings.",
                "Phone: limit ad tracking (Android: Privacy > Ads > Delete advertising ID; iOS: Privacy > Tracking = off).",
                "Review extension list monthly; remove anything unused (see browser extension audit)."],
                data={"mode": mode, "deleted_anything": False})
        report = {"platform": platform.system(), "python": platform.python_version(),
                  "hostname_known_locally": bool(socket.gethostname()),
                  "deleted_anything": False}
        return _guide("Privacy report (0562)", [
            note,
            "I do not read your browsing history, so this report is a checklist rather than a tracker log:",
            "1) Breaches: run breach_check for each email. 2) Permissions: run app_permissions_audit. 3) Accounts: account_security_guide topic forgotten_accounts + privacy_settings.",
            "4) Browser: block third-party cookies, strict tracking prevention, review extensions.",
            "5) Footprint: breach_check mode footprint, then data_removal_guide for broker opt-outs.",
            "Repeat monthly; small regular cleanups beat one big wipe."],
            data={"mode": mode, "report": report})
    except Exception:
        return _guide("Privacy cleanup", [
            "Block third-party cookies and enable strict tracking prevention in your browser settings.",
            "Nothing was deleted."])

# ---------------------------------------------------------------------- 0559
@skill(ability_id="0559", name="data_removal_guide",
       description="Draft a data-deletion request (template letter) and steps to get personal data removed from a site/broker. Covers 0559.",
       triggers=["remove my data from this site", "draft a data deletion request", "opt out of data brokers"],
       parameters=_b_schema({
           "company": {"type": "string", "description": "Site/company holding the data."},
           "your_name": {"type": "string"},
           "your_email": {"type": "string", "description": "Email linked to the account; used only in the draft."}}),
       permissions=["system"], risk="safe", idempotent=True)
def data_removal_guide(params, ctx):
    company = _b_s(params, "company") or "[Company / Website]"
    name = _b_s(params, "your_name") or "[Your full name]"
    email = _b_s(params, "your_email") or "[email linked to the account]"
    letter = (
        "Subject: Request for erasure of my personal data - %s\n\n"
        "Dear Privacy Team,\n\n"
        "I, %s (%s), request erasure of all personal data you hold about me, including my account, "
        "profile, activity history and any data shared with third parties/processors, and confirmation "
        "once deletion is complete. Please also stop processing my data for marketing and remove me from "
        "any data-broker or people-search listings you control.\n\n"
        "I make this request under applicable data-protection law (in India, the Digital Personal Data "
        "Protection Act, 2023; in the EU/UK, GDPR Article 17; in California, the CCPA/CPRA). If you need "
        "identity verification, tell me the minimum required and a secure way to provide it; do not ask "
        "for passwords or OTPs.\n\n"
        "Please confirm receipt, the scope of deletion, and the date by which it will be completed.\n\n"
        "Regards,\n%s" % (company, name, email, name))
    return _guide("Data removal helper (0559)", [
        "First use the site's own route: account Settings > Privacy > Delete account / Delete my data; screenshot the confirmation.",
        "If there is no self-service option, email the privacy contact in the site's privacy policy (often privacy@ or dpo@) with the draft letter on screen.",
        "Send from the email linked to the account; keep the sent mail and any ticket/reference number.",
        "Data brokers/people-search sites: use their opt-out page, then re-check in 2-4 weeks; listings often reappear and need repeat requests.",
        "If ignored: escalate to the company's grievance officer, then the relevant regulator (India: Data Protection Board / consumer grievance portals; EU: your data-protection authority). This is general guidance, not legal advice.",
        "Draft letter:\n\n" + letter],
        data={"company": company, "template_letter": letter})
# ---------------------------------------------------------------------------
# Part C: website/code checks, tutoring, integrity, incident guides,
# threat intel, access control, screen privacy, threat modelling.
# Defensive only, for the user's own systems / with consent. Stdlib only.
# Covers ability IDs: 0508, 0542-0550, 0552, 0563-0570, 0573, 0574,
# 0583-0585, 0587, 0588, 0592-0596, 0599.
# ---------------------------------------------------------------------------


def _c_str(params, key, default=""):
    try:
        value = (params or {}).get(key, default)
    except Exception:
        return default
    if value is None:
        return default
    return str(value).strip()


def _c_datetime_cls():
    # Works whether header provides the datetime module or the class.
    return getattr(datetime, "datetime", datetime)


def _c_utc():
    tzmod = getattr(datetime, "timezone", None)
    if tzmod is not None:
        return tzmod.utc
    try:
        return timezone.utc  # provided by header: from datetime import timezone
    except Exception:
        return None


def _c_now_utc():
    cls, utc = _c_datetime_cls(), _c_utc()
    return cls.now(utc) if utc is not None else cls.now()


def _c_grade(score):
    if score >= 90:
        return "A"
    if score >= 75:
        return "B"
    if score >= 60:
        return "C"
    if score >= 40:
        return "D"
    return "F"


def _c_version_tuple(text):
    parts = []
    for chunk in re.split(r"[.\-+_]", str(text or "")):
        match = re.match(r"(\d+)", chunk)
        if not match:
            break
        parts.append(int(match.group(1)))
    return tuple(parts) or (0,)


# --- 1. Website security / TLS / headers (0542, 0543, 0547) ----------------

@skill(
    ability_id="0542",
    name="website_security_check",
    description=(
        "Check the user's own website (or one they are authorised to test) "
        "for TLS certificate expiry and common security response headers, "
        "then grade it. Covers 0542 website checker, 0543 SSL expiry, "
        "0547 security headers."
    ),
    triggers=[
        "check my website security",
        "is my ssl certificate expiring",
        "check security headers on my site",
        "website security check",
        "how secure is my website",
    ],
    parameters={
        "type": "object",
        "properties": {
            "url": {
                "type": "string",
                "description": "HTTPS URL of the user's own site, e.g. https://example.com",
            }
        },
        "required": ["url"],
        "additionalProperties": False,
    },
    permissions=["network"],
    risk="safe",
    idempotent=True,
)
def website_security_check(params, ctx):
    try:
        raw = _c_str(params, "url")
        if not raw:
            return _fail("Tell me the address of your own website, for example https://example.com.")
        if "://" not in raw:
            raw = "https://" + raw
        parsed = urllib.parse.urlparse(raw)
        if parsed.scheme.lower() == "http":
            # HTTPS only for fetching; upgrade rather than fetch in clear.
            parsed = parsed._replace(scheme="https")
            raw = urllib.parse.urlunparse(parsed)
        if parsed.scheme.lower() != "https" or not parsed.hostname:
            return _fail("I can only check an https:// website address, and only a site you own or are authorised to test.")
        host = parsed.hostname
        try:
            port = parsed.port or 443
        except Exception:
            return _fail("That website address has an invalid port.")
        url = urllib.parse.urlunparse(parsed._replace(fragment=""))

        ssrf_error = _check_public_url(url)
        if ssrf_error:
            return _fail("I won't connect to that address: " + str(ssrf_error))

        findings = []
        recommendations = []
        score = 0
        tls = {}

        # TLS certificate check (own/authorised site only, standard handshake).
        try:
            context = ssl.create_default_context()
            with socket.create_connection((host, port), timeout=8) as sock:
                with context.wrap_socket(sock, server_hostname=host) as secure:
                    cert = secure.getpeercert() or {}
                    tls["tls_version"] = secure.version()
                    cipher = secure.cipher()
                    tls["cipher"] = cipher[0] if cipher else None
            def _flatten(field):
                out = {}
                for group in cert.get(field, ()) or ():
                    for key, value in group:
                        out[key] = value
                return out
            tls["subject"] = _flatten("subject")
            tls["issuer"] = _flatten("issuer")
            tls["not_before"] = cert.get("notBefore")
            tls["not_after"] = cert.get("notAfter")
            tls["serial"] = cert.get("serialNumber")
            sans = [v for k, v in (cert.get("subjectAltName") or ()) if k == "DNS"]
            tls["dns_names"] = sans[:20]
            score += 25
            findings.append("TLS handshake succeeded with a certificate the system trusts.")
            days_left = None
            if cert.get("notAfter"):
                try:
                    expiry = _c_datetime_cls().strptime(
                        cert["notAfter"], "%b %d %H:%M:%S %Y %Z"
                    ).replace(tzinfo=_c_utc())
                    days_left = (expiry - _c_now_utc()).days
                    tls["days_until_expiry"] = days_left
                except Exception:
                    days_left = None
            if days_left is None:
                findings.append("Certificate expiry date could not be parsed; check it with your host.")
            elif days_left < 0:
                findings.append("Certificate EXPIRED %d day(s) ago." % abs(days_left))
                recommendations.append("Renew the TLS certificate immediately and enable auto-renewal.")
            elif days_left <= 7:
                score += 3
                findings.append("Certificate expires in only %d day(s) — urgent." % days_left)
                recommendations.append("Renew the certificate now and turn on auto-renewal (e.g. Let's Encrypt / your host's auto-SSL).")
            elif days_left <= 30:
                score += 8
                findings.append("Certificate expires in %d day(s)." % days_left)
                recommendations.append("Schedule renewal and enable auto-renewal so it never lapses.")
            else:
                score += 15
                findings.append("Certificate is valid for another %d day(s)." % days_left)
            if sans and host.lower() not in [s.lower() for s in sans] and not any(
                s.startswith("*.") and host.lower().endswith(s[1:].lower()) for s in sans
            ):
                findings.append("Warning: the certificate's DNS names do not obviously include %s." % host)
                recommendations.append("Make sure the certificate covers every hostname you serve (www and apex).")
        except ssl.SSLCertVerificationError as exc:
            tls["error"] = "certificate verification failed"
            findings.append("TLS certificate verification FAILED (%s). Browsers will warn visitors." % str(exc)[:160])
            recommendations.append("Fix the certificate chain / hostname mismatch / expiry with your host or CA.")
        except Exception as exc:
            tls["error"] = str(exc)[:200]
            findings.append("Could not complete a TLS handshake to %s:%d (%s)." % (host, port, str(exc)[:160]))
            recommendations.append("Confirm the site is up, port 443 is open, and HTTPS is configured.")

        # Security headers via a single HTTPS GET (redirects re-checked).
        headers = {}
        status = None
        final_url = url

        class _CheckedRedirect(urllib.request.HTTPRedirectHandler):
            def redirect_request(self, req, fp, code, msg, hdrs, newurl):
                target = urllib.parse.urljoin(req.full_url, newurl)
                if urllib.parse.urlparse(target).scheme.lower() != "https":
                    raise ValueError("redirect to non-HTTPS blocked")
                err = _check_public_url(target)
                if err:
                    raise ValueError("redirect blocked: " + str(err))
                return urllib.request.HTTPRedirectHandler.redirect_request(
                    self, req, fp, code, msg, hdrs, target
                )

        try:
            opener = urllib.request.build_opener(_CheckedRedirect())
            request = urllib.request.Request(
                url,
                method="GET",
                headers={"User-Agent": "Sunday-Security-Check/1.0 (owner-requested)"},
            )
            try:
                with opener.open(request, timeout=8) as response:
                    status = getattr(response, "status", None) or response.getcode()
                    final_url = response.geturl()
                    headers = {k.lower(): v for k, v in response.headers.items()}
                    response.read(200 * 1024)
            except urllib.error.HTTPError as exc:
                status = exc.code
                final_url = exc.geturl() if hasattr(exc, "geturl") else url
                headers = {k.lower(): v for k, v in (exc.headers.items() if exc.headers else [])}
                try:
                    exc.read(200 * 1024)
                except Exception:
                    pass
        except Exception as exc:
            findings.append("HTTPS request did not complete (%s); headers were not checked." % str(exc)[:160])

        header_checks = []
        if headers:
            csp = headers.get("content-security-policy", "")
            checks = [
                ("strict-transport-security", 15, "HSTS",
                 "Add Strict-Transport-Security: max-age=31536000; includeSubDomains (after confirming HTTPS works everywhere)."),
                ("content-security-policy", 15, "Content-Security-Policy",
                 "Add a Content-Security-Policy; start in report-only mode, then enforce a tight policy."),
                ("x-content-type-options", 10, "X-Content-Type-Options",
                 "Add X-Content-Type-Options: nosniff."),
                ("referrer-policy", 5, "Referrer-Policy",
                 "Add Referrer-Policy: strict-origin-when-cross-origin (or stricter)."),
                ("permissions-policy", 5, "Permissions-Policy",
                 "Add a Permissions-Policy disabling camera/microphone/geolocation unless needed."),
            ]
            for name, points, label, advice in checks:
                present = name in headers and bool(headers[name].strip())
                if name == "x-content-type-options":
                    present = present and "nosniff" in headers[name].lower()
                header_checks.append({"header": name, "present": present,
                                      "value": headers.get(name, "")[:200]})
                if present:
                    score += points
                    findings.append("%s is set." % label)
                else:
                    findings.append("%s is missing." % label)
                    recommendations.append(advice)
            frame_ok = ("x-frame-options" in headers) or ("frame-ancestors" in csp.lower())
            header_checks.append({"header": "x-frame-options / frame-ancestors",
                                  "present": frame_ok,
                                  "value": (headers.get("x-frame-options") or "")[:200]})
            if frame_ok:
                score += 10
                findings.append("Clickjacking protection (frame options / frame-ancestors) is set.")
            else:
                findings.append("No clickjacking protection header found.")
                recommendations.append("Add X-Frame-Options: DENY (or SAMEORIGIN), or CSP frame-ancestors 'none'.")
            if "server" in headers or "x-powered-by" in headers:
                findings.append("Server banner is exposed (%s); hiding version details reduces fingerprinting."
                                  % (headers.get("x-powered-by") or headers.get("server", ""))[:80])
                recommendations.append("Remove or genericise Server / X-Powered-By headers where your stack allows.")
            cookie = headers.get("set-cookie", "")
            if cookie:
                missing = [flag for flag in ("secure", "httponly", "samesite")
                           if flag not in cookie.lower()]
                if missing:
                    findings.append("A cookie was set without: %s." % ", ".join(missing))
                    recommendations.append("Set Secure, HttpOnly and SameSite on session cookies.")
                else:
                    findings.append("Cookies seen include Secure, HttpOnly and SameSite.")

        score = max(0, min(100, score))
        grade = _c_grade(score)
        days = tls.get("days_until_expiry")
        speech = (
            "%s scored %d out of 100, grade %s. " % (host, score, grade)
            + ("Certificate expires in %d days. " % days if isinstance(days, int) else "")
            + (findings[0] if findings else "")
            + (" Top fix: " + recommendations[0] if recommendations else " No major header or TLS issues found.")
        )
        lines = [
            "## Website security check — %s" % host,
            "",
            "**Score: %d/100 (grade %s)** · HTTP status: %s · Final URL: %s"
            % (score, grade, status if status is not None else "n/a", final_url),
            "",
            "### Findings",
        ]
        lines += ["- " + item for item in findings] or ["- No findings recorded."]
        if recommendations:
            lines += ["", "### Recommended fixes (in priority order)"]
            lines += ["%d. %s" % (i + 1, item) for i, item in enumerate(recommendations)]
        lines += [
            "",
            "_Only run this on sites you own or are authorised to test. "
            "This checks TLS + headers only — it is not a penetration test._",
        ]
        return _ok(speech, display="\n".join(lines), data={
            "url": url, "final_url": final_url, "host": host, "status": status,
            "score": score, "grade": grade, "tls": tls,
            "headers": header_checks, "findings": findings,
            "recommendations": recommendations,
        })
    except Exception as exc:
        return _fail("Website check could not finish: " + str(exc)[:200])


# --- 2. Code security scan (0544, 0545, 0546) -------------------------------

_C_SECRET_PATTERNS = [
    ("OpenAI-style API key", re.compile(r"sk-[A-Za-z0-9_\-]{16,}")),
    ("AWS access key ID", re.compile(r"\bAKIA[0-9A-Z]{16}\b")),
    ("GitHub token", re.compile(r"\b(?:ghp|gho|ghu|ghs|ghr)_[A-Za-z0-9]{20,}\b|github_pat_[A-Za-z0-9_]{20,}")),
    ("Slack token", re.compile(r"\bxox[baprs]-[A-Za-z0-9\-]{10,}\b")),
    ("Google API key", re.compile(r"\bAIza[0-9A-Za-z_\-]{20,}\b")),
    ("Private key block", re.compile(r"-----BEGIN (?:RSA |EC |OPENSSH |PGP )?PRIVATE KEY-----")),
    ("Bearer token", re.compile(r"(?i)\bBearer\s+[A-Za-z0-9_\-\.]{20,}")),
    ("Hard-coded credential assignment",
     re.compile(r"(?i)\b(?:password|passwd|pwd|api[_-]?key|secret|access[_-]?token|auth[_-]?token)\s*[:=]\s*[\"']([^\"'\s]{6,})[\"']")),
]

_C_RISKY_PATTERNS = [
    ("shell=True in subprocess (command injection risk)", re.compile(r"shell\s*=\s*True")),
    ("os.system() call (command injection risk)", re.compile(r"\bos\.system\s*\(")),
    ("eval() on data (code execution risk)", re.compile(r"(?<![\w.])eval\s*\(")),
    ("exec() on data (code execution risk)", re.compile(r"(?<![\w.])exec\s*\(")),
    ("pickle deserialisation (unsafe on untrusted data)", re.compile(r"\bpickle\.loads?\s*\(")),
    ("yaml.load without SafeLoader", re.compile(r"\byaml\.load\s*\((?![^)]*SafeLoader)")),
    ("TLS verification disabled (verify=False)", re.compile(r"verify\s*=\s*False")),
    ("Weak hash MD5/SHA1", re.compile(r"\bhashlib\.(?:md5|sha1)\s*\(")),
    ("DEBUG = True left on", re.compile(r"(?i)^\s*DEBUG\s*=\s*True\b")),
    ("innerHTML assignment (XSS risk if data is untrusted)", re.compile(r"\.innerHTML\s*=")),
    ("document.write (XSS / performance risk)", re.compile(r"\bdocument\.write\s*\(")),
    ("SQL built with string formatting (injection risk)",
     re.compile(r"(?i)\b(?:execute|executemany)\s*\(\s*(?:f[\"']|[\"'][^\"']*[\"']\s*(?:%|\+|\.format))")),
    ("Flask/Django secret or host wildcard",
     re.compile(r"(?i)ALLOWED_HOSTS\s*=\s*\[\s*[\"']\*[\"']")),
]

_C_SKIP_DIRS = {
    ".git", "venv", ".venv", "env", "node_modules", "__pycache__",
    ".idea", ".vscode", "dist", "build", ".next", "target", ".tox",
}
_C_TEXT_EXTS = {
    ".py", ".js", ".jsx", ".ts", ".tsx", ".java", ".c", ".h", ".cpp",
    ".cs", ".go", ".rb", ".php", ".sh", ".ps1", ".bat", ".yml", ".yaml",
    ".toml", ".ini", ".cfg", ".env", ".json", ".txt", ".md", ".html",
    ".xml", ".sql", ".tf", "",
}
# Versions below these are old enough that a review is worthwhile; this is
# NOT a claim that a specific CVE applies — pip-audit decides that.
_C_OLD_PACKAGE_FLOORS = {
    "requests": "2.32.3", "urllib3": "2.2.2", "pillow": "10.3.0",
    "django": "4.2.16", "flask": "3.0.3", "cryptography": "42.0.8",
    "pyyaml": "6.0.2", "setuptools": "70.0.0", "jinja2": "3.1.4",
    "werkzeug": "3.0.3", "sqlalchemy": "2.0.31", "fastapi": "0.111.0",
    "pydantic": "2.7.0", "aiohttp": "3.9.5", "certifi": "2024.7.4",
}
_C_PLACEHOLDER_HINTS = (
    "example", "your_", "your-", "changeme", "change-me", "placeholder",
    "xxxx", "test", "dummy", "sample", "os.environ", "getenv", "<", "${",
    "redacted", "not-a-real", "fake",
)


@skill(
    ability_id="0544",
    name="code_security_scan",
    description=(
        "Scan the user's own code folder for leaked secrets (values always "
        "redacted), risky code patterns, and unpinned/outdated dependencies. "
        "Covers 0544 code scanner, 0545 secret leak finder, 0546 dependency advisor."
    ),
    triggers=[
        "scan my code for security issues",
        "find leaked api keys in my project",
        "check my dependencies for updates",
        "code security scan",
        "did i commit a secret",
    ],
    parameters={
        "type": "object",
        "properties": {
            "path": {
                "type": "string",
                "description": "Scoped folder or file of the user's own code to scan.",
            }
        },
        "required": ["path"],
        "additionalProperties": False,
    },
    permissions=["files"],
    risk="safe",
    idempotent=True,
)
def code_security_scan(params, ctx):
    try:
        raw_path = _c_str(params, "path")
        if not raw_path:
            return _fail("Tell me the folder of your own code to scan.")
        root = _scoped_path(ctx, raw_path)
        if root is None:
            return _fail("That path is outside the folders I'm allowed to read. Pick a folder inside the approved scope.")
        if not root.exists():
            return _fail("That path does not exist: %s" % raw_path)

        files = []
        if root.is_file():
            files = [root]
        else:
            for dirpath, dirnames, filenames in os.walk(str(root)):
                dirnames[:] = [d for d in dirnames if d not in _C_SKIP_DIRS]
                for name in sorted(filenames):
                    files.append(Path(dirpath) / name)
                    if len(files) >= 500:
                        break
                if len(files) >= 500:
                    break
        truncated = len(files) >= 500

        secret_hits = []
        risky_hits = []
        dep_notes = []
        scanned = 0
        saw_requirements = False
        saw_package_json = False

        for file_path in files:
            try:
                if file_path.suffix.lower() not in _C_TEXT_EXTS:
                    continue
                if file_path.stat().st_size > 1024 * 1024:
                    continue
                text = file_path.read_text(encoding="utf-8", errors="ignore")
            except Exception:
                continue
            scanned += 1
            try:
                rel = str(file_path.relative_to(root)) if root.is_dir() else file_path.name
            except Exception:
                rel = file_path.name
            if file_path.name == "package.json":
                saw_package_json = True
            if file_path.name.lower().startswith("requirements") and file_path.suffix == ".txt":
                saw_requirements = True
                for lineno, line in enumerate(text.splitlines(), 1):
                    stripped = line.strip()
                    if not stripped or stripped.startswith(("#", "-")):
                        continue
                    match = re.match(r"^([A-Za-z0-9_.\-]+)\s*(.*)$", stripped)
                    if not match:
                        continue
                    package, spec = match.group(1).lower(), match.group(2).strip()
                    pinned = re.match(r"^==\s*([0-9][0-9A-Za-z.\-]*)", spec)
                    if not pinned:
                        dep_notes.append(
                            "%s:%d — `%s` is unpinned (%s); pin an exact version so builds are reproducible."
                            % (rel, lineno, package, spec or "no version"))
                    else:
                        floor = _C_OLD_PACKAGE_FLOORS.get(package)
                        if floor and _c_version_tuple(pinned.group(1)) < _c_version_tuple(floor):
                            dep_notes.append(
                                "%s:%d — `%s==%s` is old (review at least %s); run pip-audit to see if known CVEs apply."
                                % (rel, lineno, package, pinned.group(1), floor))
            for lineno, line in enumerate(text.splitlines(), 1):
                if len(secret_hits) < 200:
                    for label, pattern in _C_SECRET_PATTERNS:
                        match = pattern.search(line)
                        if not match:
                            continue
                        if label == "Hard-coded credential assignment":
                            value = (match.group(1) or "").lower()
                            if any(hint in value for hint in _C_PLACEHOLDER_HINTS):
                                continue
                        # Never output the matched value — location + type only.
                        secret_hits.append({"file": rel, "line": lineno, "type": label})
                        break
                if len(risky_hits) < 200:
                    for label, pattern in _C_RISKY_PATTERNS:
                        if pattern.search(line):
                            risky_hits.append({"file": rel, "line": lineno, "type": label})
                            break

        advice = []
        if secret_hits:
            advice += [
                "Treat every flagged secret as compromised: rotate/revoke it at the provider first — deleting the line is not enough.",
                "Move secrets to environment variables or a secret manager, add `.env` to `.gitignore`, and purge the secret from git history (e.g. git filter-repo) before sharing the repo.",
                "Check provider logs for use of the leaked key by anyone else.",
            ]
        if risky_hits:
            advice.append("Review each risky pattern: prefer argument lists over shell=True, never eval/pickle untrusted data, keep TLS verification on, and use parameterised SQL.")
        if saw_requirements:
            advice.append("Audit dependencies with: `python -m pip install pip-audit` then `pip-audit -r requirements.txt` (run it yourself; I only suggest the command).")
        if saw_package_json:
            advice.append("Audit JS dependencies with `npm audit` and review `npm outdated` before upgrading majors.")
        if not advice:
            advice.append("No obvious secrets, risky patterns, or dependency notes in the scanned files. Still run pip-audit / npm audit and a real review before release.")

        speech = (
            "Scanned %d files. Found %d possible leaked secret(s), %d risky code pattern(s), "
            "and %d dependency note(s). Secret values are redacted."
            % (scanned, len(secret_hits), len(risky_hits), len(dep_notes))
        )
        lines = ["## Code security scan — %s" % root, "", speech]
        if truncated:
            lines.append("\n_Note: scan capped at 500 files; scan subfolders separately for full coverage._")
        if secret_hits:
            lines += ["", "### Possible leaked secrets (values redacted)"]
            lines += ["- `%s:%d` — %s: `***redacted***`" % (h["file"], h["line"], h["type"])
                      for h in secret_hits[:50]]
        if risky_hits:
            lines += ["", "### Risky code patterns"]
            lines += ["- `%s:%d` — %s" % (h["file"], h["line"], h["type"])
                      for h in risky_hits[:50]]
        if dep_notes:
            lines += ["", "### Dependency notes"]
            lines += ["- " + note for note in dep_notes[:50]]
        lines += ["", "### What to do next"]
        lines += ["%d. %s" % (i + 1, item) for i, item in enumerate(advice)]
        return _ok(speech, display="\n".join(lines), data={
            "root": str(root), "files_scanned": scanned, "truncated": truncated,
            "secret_hits": secret_hits, "risky_hits": risky_hits,
            "dependency_notes": dep_notes, "advice": advice,
        })
    except Exception as exc:
        return _fail("Code scan could not finish: " + str(exc)[:200])


# --- 3. Security tutor (0548, 0549, 0550, 0596, 0599) ------------------------

_C_TUTOR_LESSONS = {
    "ctf": (
        "CTF coach — learn by solving, legally",
        [
            "What a CTF is: a legal, gamified security challenge. Categories: web, crypto, forensics, reverse engineering, pwn (binary exploitation), OSINT, misc. You capture a flag string (e.g. flag{...}) to prove the solve.",
            "Golden rule: only attack systems built for it — CTF platforms, your own lab, or systems with written permission. Anything else is a crime, not practice.",
            "Start beginner-friendly: picoCTF (free, guided), TryHackMe learning paths, HackTheBox Academy. Do 30-45 focused minutes a day rather than rare marathons.",
            "Workflow per challenge: read the prompt twice → note what you control (inputs, files, source) → form one hypothesis → test small → write down every command and result.",
            "Stuck for 30+ minutes? Read a hint or another writeup, then re-solve it yourself from scratch. That re-solve is where the learning happens.",
            "Keep a notes repo of techniques (not flags): the trick, the tool, the command. Review it before each new event.",
            "Build a small toolkit as you go: a Linux VM, Burp Suite Community, CyberChef, Wireshark, Python. Learn one tool deeply at a time.",
            "After each solve ask: how would I defend against this in real code? That defensive flip is what employers value.",
        ],
    ),
    "how_attacks_work": (
        "How attacks work — so you can defend (concepts only)",
        [
            "Phishing/social engineering: attackers impersonate someone trusted and manufacture urgency so you click, pay, or reveal a code. Defence: slow down, verify via a separate channel, never share OTPs.",
            "Credential stuffing: passwords leaked from one site are tried automatically on many others. Defence: unique password per site (password manager) + two-factor authentication.",
            "Malware delivery: malicious attachments, fake downloads, and trojanised installers. Defence: official sources only, keep software updated, least-privilege accounts, tested backups.",
            "Web flaws (concept): injection means user input is treated as commands/queries; XSS means untrusted script runs in a victim's browser. Defence: parameterised queries, output encoding, input validation, security headers.",
            "Man-in-the-middle on hostile Wi-Fi: traffic can be observed or tampered with if unencrypted. Defence: HTTPS everywhere, VPN on untrusted networks, heed certificate warnings.",
            "SIM swap / account recovery abuse: attackers convince a carrier or support desk they are you. Defence: carrier PIN/port freeze where offered, authenticator-app or hardware-key 2FA over SMS where possible, recovery codes stored offline.",
            "Ransomware: files are encrypted and backups targeted first. Defence: offline/immutable backups, patching, not running as admin day-to-day, email filtering.",
            "The pattern in almost every attack: a human or patching gap, not movie-style hacking. Patch, use unique passwords + 2FA, back up, and verify unusual requests — that stops most of it.",
        ],
    ),
    "lab_builder": (
        "Build a safe home security lab",
        [
            "Goal: a place where breaking things is legal and consequence-free. Everything stays on your machine or on training platforms.",
            "Install a hypervisor: VirtualBox (free) or VMware Workstation. Give the lab VM 2-4 GB RAM to start; enable snapshots so you can roll back instantly.",
            "Create one attacker/learner VM (Kali Linux or your normal Linux) and, separately, target VMs that are intentionally vulnerable (e.g. Metasploitable, DVWA, OWASP Juice Shop) — only ever attack these or platform machines.",
            "Network safety: use Host-Only or an isolated NAT network for lab VMs. Never expose a vulnerable target to your home LAN or the internet, and never port-forward it.",
            "Snapshot before every experiment; revert after. Keep lab VMs patched on the host side and do not reuse real passwords inside the lab.",
            "Prefer hosted labs when starting: TryHackMe and HackTheBox give you legal targets with guidance, no local setup risk.",
            "Practice loop: pick one skill (e.g. reading HTTP requests in Burp), do a guided room, write notes, then repeat unaided in your local lab.",
            "Hard boundaries: no scanning or testing other people's networks, websites, or accounts — even 'just to check'. Permission first, in writing, every time.",
        ],
    ),
    "social_engineering": (
        "Social engineering coach — spot the manipulation",
        [
            "Core tricks: authority ('I'm from the bank/police'), urgency ('account closes in 10 minutes'), fear, greed, helpfulness, and secrecy ('don't tell anyone').",
            "Red flags: unexpected contact, pressure to act now, requests for OTP/PIN/password, gift-card or crypto payment, links to lookalike sites, caller ID that looks official (it can be spoofed).",
            "The one rule that defeats most of it: stop, hang up / don't click, and contact the organisation yourself on a number/address you already trust.",
            "No legitimate bank, company, or government office will ever ask for your OTP, PIN, or full password. Anyone who does is a scammer — no exceptions.",
            "Verify people too: agree a family code word for emergencies; be suspicious of voice/video that could be AI-cloned, especially urgent money requests — call back on the known number.",
            "At work: verify payment-detail changes and unusual executive requests through a second channel before acting, however senior the requester seems.",
            "If you already shared something: change passwords from a clean device, revoke sessions, call your bank, and report it — speed matters more than embarrassment.",
            "Practise spotting: read real scam examples (bank/CERT-In advisories) and name the trick being used in each. Naming it breaks its power.",
        ],
    ),
    "family_drill": (
        "Family security drill — consent-based practice (no real phishing)",
        [
            "Consent first: agree with every participant beforehand that drills will happen, what form they take, and that anyone can opt out. Never send deceptive messages to people who have not agreed, and never collect real passwords or OTPs.",
            "Safest format: tabletop practice. Read out example scam messages/calls together and have each person say what they would do and which red flags they spotted.",
            "Scenario set: fake bank call asking for OTP, 'parcel held, pay fee' SMS, relative in trouble asking for money, fake job offer asking for a deposit, QR code that asks you to pay to 'receive' money.",
            "Teach the household rules: (1) OTP/PIN/password are never shared, (2) verify by calling back on a known number, (3) family code word for emergencies, (4) pause before any urgent payment.",
            "Score kindly: celebrate catches, debrief misses without blame, and write down one improvement per person. Shame makes people hide real incidents.",
            "Add a practical round: everyone locates their bank's fraud number, turns on 2FA for one account, and checks their phone's lock + backup status.",
            "Repeat briefly every month or two with fresh examples from current scam advisories; keep it short and friendly.",
            "If a real incident happens, the drill rule applies: tell family immediately, call the bank, and report — no embarrassment, speed first.",
        ],
    ),
}


@skill(
    ability_id="0548",
    name="security_tutor",
    description=(
        "Defensive security lessons: CTF coaching, how attacks work, safe lab "
        "building, social-engineering awareness, and consent-based family "
        "drills. Covers 0548, 0549, 0550, 0596, 0599."
    ),
    triggers=[
        "teach me ctf",
        "how do attacks work",
        "help me build a security lab",
        "how do i spot social engineering",
        "run a family security drill",
    ],
    parameters={
        "type": "object",
        "properties": {
            "topic": {
                "type": "string",
                "enum": ["ctf", "how_attacks_work", "lab_builder",
                         "social_engineering", "family_drill"],
            },
            "focus": {
                "type": "string",
                "description": "Optional specific question or focus area.",
            },
        },
        "required": ["topic"],
        "additionalProperties": False,
    },
    permissions=["system"],
    risk="safe",
    idempotent=True,
)
def security_tutor(params, ctx):
    try:
        topic = _c_str(params, "topic", "ctf").lower()
        lesson = _C_TUTOR_LESSONS.get(topic)
        if lesson is None:
            return _guide(
                "Security tutor — pick a topic",
                ["ctf — capture-the-flag coaching",
                 "how_attacks_work — attack concepts and defences",
                 "lab_builder — a safe, legal home lab",
                 "social_engineering — spotting manipulation",
                 "family_drill — consent-based family practice"],
                data={"topics": sorted(_C_TUTOR_LESSONS.keys())},
            )
        title, steps = lesson
        focus = _c_str(params, "focus")
        steps = list(steps)
        if focus:
            steps.append("Your focus — \"%s\": map it to the steps above, practise it only in a lab/platform, and note the defence for each technique you learn." % focus[:200])
        return _guide(title, steps, data={"topic": topic})
    except Exception as exc:
        return _fail("Tutor lesson could not load: " + str(exc)[:200])


# --- 4. File integrity monitor (0552) ----------------------------------------

def _c_hash_file(path):
    digest = hashlib.sha256()
    with open(str(path), "rb") as handle:
        while True:
            chunk = handle.read(1024 * 1024)
            if not chunk:
                break
            digest.update(chunk)
    return digest.hexdigest()


def _c_collect_hashes(root, cap=5000):
    entries = {}
    truncated = False
    if root.is_file():
        targets = [(root.name, root)]
    else:
        targets = []
        for dirpath, dirnames, filenames in os.walk(str(root)):
            dirnames[:] = [d for d in dirnames if d != "__pycache__"]
            for name in sorted(filenames):
                full = Path(dirpath) / name
                try:
                    rel = str(full.relative_to(root))
                except Exception:
                    rel = name
                targets.append((rel, full))
                if len(targets) >= cap:
                    truncated = True
                    break
            if truncated:
                break
    for rel, full in targets:
        try:
            if full.is_symlink() or not full.is_file():
                continue
            stat = full.stat()
            entries[rel] = {
                "sha256": _c_hash_file(full),
                "size": stat.st_size,
                "mtime": int(stat.st_mtime),
            }
        except Exception:
            continue
    return entries, truncated


@skill(
    ability_id="0552",
    name="file_integrity_monitor",
    description=(
        "Create a SHA-256 baseline for the user's own file/folder and later "
        "report added, removed, or changed files. Covers 0552."
    ),
    triggers=[
        "baseline my important files",
        "check if my files changed",
        "file integrity check",
        "monitor this folder for changes",
    ],
    parameters={
        "type": "object",
        "properties": {
            "mode": {"type": "string", "enum": ["baseline", "check"]},
            "path": {
                "type": "string",
                "description": "Scoped file or folder owned by the user.",
            },
        },
        "required": ["mode", "path"],
        "additionalProperties": False,
    },
    permissions=["files"],
    risk="safe",
    idempotent=True,
)
def file_integrity_monitor(params, ctx):
    try:
        mode = _c_str(params, "mode").lower()
        raw_path = _c_str(params, "path")
        if mode not in ("baseline", "check"):
            return _fail("Use mode 'baseline' first, then 'check' later.")
        if not raw_path:
            return _fail("Tell me which of your files or folders to monitor.")
        root = _scoped_path(ctx, raw_path)
        if root is None:
            return _fail("That path is outside the folders I'm allowed to read.")
        if not root.exists():
            return _fail("That path does not exist: %s" % raw_path)

        store = _storage(ctx) / "file_integrity_baselines.json"
        baselines = {}
        try:
            if store.exists():
                loaded = json.loads(store.read_text(encoding="utf-8"))
                if isinstance(loaded, dict):
                    baselines = loaded
        except Exception:
            baselines = {}
        key = str(root)

        current, truncated = _c_collect_hashes(root)
        if not current:
            return _fail("No readable files found there to hash.")

        if mode == "baseline":
            baselines[key] = {
                "created_at": _c_now_utc().isoformat(),
                "files": current,
                "truncated": truncated,
            }
            try:
                store.parent.mkdir(parents=True, exist_ok=True)
                tmp = store.with_suffix(".tmp")
                tmp.write_text(json.dumps(baselines, indent=2), encoding="utf-8")
                os.replace(str(tmp), str(store))
            except Exception as exc:
                return _fail("Could not save the baseline: " + str(exc)[:160])
            speech = "Baseline saved for %d file(s) under %s." % (len(current), root)
            if truncated:
                speech += " Note: capped at 5000 files."
            return _ok(speech, display=(
                "## File integrity baseline\n\n- Path: `%s`\n- Files hashed (SHA-256): %d\n"
                "- Stored in: `%s`\n\nRun mode `check` later to see added/removed/changed files. "
                "Re-baseline only after changes you recognise and trust." % (root, len(current), store)
            ), data={"path": key, "files": len(current), "truncated": truncated,
                     "baseline_file": str(store)})

        record = baselines.get(key)
        if not record or not isinstance(record.get("files"), dict):
            return _guide(
                "No baseline yet for that path",
                ["Run file_integrity_monitor with mode 'baseline' for %s first." % root,
                 "Only baseline a state you trust (e.g. right after a clean install or verified backup).",
                 "Then run mode 'check' any time to diff against it."],
                data={"path": key, "baseline_exists": False},
            )
        old = record["files"]
        added = sorted(set(current) - set(old))
        removed = sorted(set(old) - set(current))
        changed = sorted(
            name for name in set(current) & set(old)
            if current[name].get("sha256") != old[name].get("sha256")
        )
        unchanged = len(set(current) & set(old)) - len(changed)
        clean = not (added or removed or changed)
        speech = (
            "Integrity check clean: all %d file(s) match the baseline." % unchanged
            if clean else
            "Integrity check found %d changed, %d added, %d removed file(s); %d unchanged."
            % (len(changed), len(added), len(removed), unchanged)
        )
        lines = ["## File integrity check — %s" % root, "",
                 "Baseline from: %s" % record.get("created_at", "unknown"), "", speech]
        for label, names in (("Changed", changed), ("Added", added), ("Removed", removed)):
            if names:
                lines += ["", "### %s (%d)" % (label, len(names))]
                lines += ["- `%s`" % name for name in names[:100]]
                if len(names) > 100:
                    lines.append("- …and %d more" % (len(names) - 100))
        if not clean:
            lines += ["", "If you don't recognise these changes, treat it as a possible "
                          "compromise: disconnect from the network, preserve evidence, "
                          "and follow the suspected-hack incident guide before re-baselining."]
        return _ok(speech, display="\n".join(lines), data={
            "path": key, "clean": clean, "changed": changed[:500],
            "added": added[:500], "removed": removed[:500],
            "unchanged": unchanged, "truncated": truncated,
            "baseline_created_at": record.get("created_at"),
        })
    except Exception as exc:
        return _fail("Integrity check could not finish: " + str(exc)[:200])


# --- 5. Incident guide (0563-0570) -------------------------------------------

_C_INCIDENT_GUIDES = {
    "identity_theft": (
        "Identity theft — calm step-by-step",
        [
            "Breathe. Work the list in order; speed on money/accounts first, paperwork after.",
            "Call your bank(s) and card issuers: report fraud, block affected cards/accounts, ask for a fraud alert/note and written confirmation.",
            "From a clean device, change passwords for email first (it resets everything else), then banking, then other accounts; turn on two-factor authentication and revoke unknown sessions.",
            "Report it: India's National Cyber Crime Reporting Portal — cybercrime.gov.in — and your local police station; keep the acknowledgement number.",
            "For financial fraud in India, call the 1930 helpline immediately (the 'golden hour' matters for freezing transferred funds).",
            "Check what was exposed (Aadhaar/PAN/passport copies, etc.), note where you shared them, and watch for new accounts/loans in your name via credit reports (CIBIL/Experian/Equifax/CRIF).",
            "Place fraud alerts / disputes with credit bureaus for anything you did not open; keep copies of every dispute.",
            "Preserve evidence: screenshots with dates/URLs, message headers, transaction IDs — originals untouched, copies for sharing.",
            "Tell family/employer if impersonation is likely, agree a verification code word, and stay alert for follow-up scams quoting real details.",
        ],
    ),
    "account_recovery": (
        "Recover a hacked account",
        [
            "Use a clean, trusted device — not the one you suspect is compromised.",
            "Try the provider's official recovery flow (type the address yourself; never use links from messages about the hack).",
            "If you get in: change the password to a unique one, enable two-factor authentication (authenticator app/hardware key preferred), and revoke all other sessions/devices.",
            "Check recovery email/phone, forwarding rules, filters, and connected third-party apps — attackers plant these to stay in. Remove anything you don't recognise.",
            "Check sent mail / activity logs for what the attacker did and warn contacts if messages were sent as you.",
            "If locked out: use the provider's identity-verification recovery, then secure the email account it resets through — email first, always.",
            "Change the same/old password anywhere else it was reused; a password manager makes this feasible.",
            "Report the compromise on cybercrime.gov.in if money, identity documents, or extortion are involved; call 1930 immediately for financial fraud.",
        ],
    ),
    "suspected_hack": (
        "Suspected hack — first hour playbook",
        [
            "Stay calm and don't delete anything yet — evidence first, cleanup second.",
            "Disconnect the suspect device from Wi-Fi/ethernet (airplane mode / unplug) to stop further access or spread, unless it's actively encrypting files — then power it off.",
            "From a separate clean device, secure email and banking: new unique passwords, 2FA on, revoke sessions. Call your bank if money may be involved (India: 1930 for financial fraud).",
            "Note a timeline: when you noticed it, symptoms, recent downloads/links, any ransom or warning messages. Photograph screens with your phone.",
            "Run a full antivirus scan (e.g. Windows Security offline scan) after evidence is preserved; note exactly what it finds before removing.",
            "Decide honestly: for banking/work/sensitive machines, a clean OS reinstall from official media + restore from a known-clean backup is the only sure cleanup.",
            "Change passwords that were typed/stored on the device, from the clean device, and re-issue 2FA/recovery codes if they may have been exposed.",
            "Report: cybercrime.gov.in (India), your employer IT if it's a work device, and the platform involved. Keep acknowledgement numbers.",
            "Afterwards: patch everything, enable automatic updates, least-privilege daily account, tested backups — then write down what you'll do differently.",
        ],
    ),
    "preserve_evidence": (
        "Preserve evidence properly",
        [
            "Don't delete, edit, or 'clean up' messages, files, or logs — originals matter.",
            "Screenshot with context: full screen showing sender, number/URL, date and time. Also photograph the device screen with another phone if needed.",
            "Export originals where possible: email with full headers (.eml), chat exports, call logs, transaction receipts/UTR numbers, bank statements.",
            "Write a timeline while it's fresh: dates, times (with timezone), what happened, who you contacted, reference numbers.",
            "Copy evidence to two places (e.g. a folder + cloud/USB), then hash key files (SHA-256) so you can prove they weren't altered.",
            "Record identifiers exactly: phone numbers, account handles, URLs, wallet addresses, device IMEIs — copy, don't retype.",
            "Share copies, not originals, with police/bank/platform; note who received what and when.",
            "File the report (cybercrime.gov.in in India; 1930 for financial fraud) and attach evidence; keep the acknowledgement.",
        ],
    ),
    "cybercrime_report": (
        "Report cybercrime in India",
        [
            "Financial fraud right now? Call 1930 immediately — early reporting improves the chance funds are frozen. Then call your bank and block cards/accounts.",
            "File online at the National Cyber Crime Reporting Portal: cybercrime.gov.in ('Report Cyber Crime' → the category that fits; financial fraud has its own track).",
            "Keep ready: your ID, incident date/time, transaction IDs/UTR, amounts, suspect numbers/URLs/handles, screenshots and exports of evidence.",
            "Describe facts plainly in order: what happened, when, how much, what you've already done. Attach evidence files; note the acknowledgement/complaint number.",
            "Also report to your local police station if asked or if the portal directs you; carry printed copies and ID.",
            "Report in parallel to the platform involved (bank, UPI app, social network, telecom) through their official in-app/official-site channels.",
            "For organisational incidents, CERT-In (cert-in.org.in) is India's national incident-response body; employers usually handle that reporting.",
            "Follow up with the acknowledgement number, respond to requests for documents, and beware 'officers' calling to ask for money/OTP to 'release' your case — that's a second scam.",
        ],
    ),
    "bank_fraud": (
        "Bank / UPI fraud — act in the golden hour",
        [
            "Call 1930 (India's financial cyber-fraud helpline) immediately, then your bank's official fraud number (from the card/app, not from a message). Ask to block cards/accounts/UPI and freeze/dispute the transactions.",
            "Note every transaction: amount, time, UTR/reference ID, beneficiary. Screenshot statements before anything changes.",
            "Change net-banking/UPI PINs and passwords from a clean device; revoke unknown devices/sessions in the banking app.",
            "File on cybercrime.gov.in with the transaction details and evidence; keep the acknowledgement number for the bank dispute.",
            "Submit the bank's written dispute/chargeback form within their deadline and keep stamped copies; ask about RBI's limited-liability rules for unauthorised transactions and timelines.",
            "Check for follow-on access: email, SIM, and other wallets/accounts using the same credentials — secure email first, enable 2FA.",
            "Never pay anyone who promises to 'recover' the money for a fee or asks for OTP/screen-sharing — recovery scams target fraud victims.",
            "Keep a single folder: timeline, call logs (who/when/reference), statements, complaint copies. Follow up weekly until closed.",
        ],
    ),
    "sim_swap": (
        "SIM swap — protect and recover your number",
        [
            "Warning signs: sudden 'no service', unexpected SIM-change messages, OTPs you didn't request, accounts locking you out.",
            "Immediately call your telecom operator from another phone: report suspected SIM swap, ask to block the SIM/number and flag the account; visit a store with ID if required to re-issue safely.",
            "Treat SMS-OTP accounts as exposed: from a clean device, change banking/email passwords, revoke sessions, and switch 2FA to an authenticator app or hardware key where possible.",
            "Call your bank (and 1930 if money moved): block UPI/cards, dispute transactions, note reference numbers.",
            "Report on cybercrime.gov.in and to local police; keep the operator's complaint number.",
            "Prevention: set a carrier account PIN/password, ask about SIM-change/port-out locks your operator offers, never share OTPs, and limit where your number is posted publicly.",
            "Use unique passwords + app-based 2FA so a stolen number alone can't unlock accounts; store recovery codes offline.",
        ],
    ),
    "lost_device": (
        "Lost or stolen device — secure it fast",
        [
            "Try to locate/ring/lock it: Google Find My Device (android.com/find) or Apple Find My (icloud.com/find). Mark as lost with a contact number.",
            "Decide on remote wipe: wipe if sensitive data is at risk and recovery looks unlikely — note wiping may end location tracking, so lock + locate first when safe.",
            "Call your carrier: block the SIM, report the IMEI (on the box/bill) and ask about blacklisting; get a new SIM with the same number only through the carrier's verified process.",
            "From a clean device, change email and banking passwords, revoke the lost device's sessions (Google/Apple/Microsoft account device lists), and review recent account activity.",
            "Block payment apps/cards linked to the phone via your bank; watch statements. India financial fraud: 1930.",
            "File a police report (needed for insurance/IMEI blocking) and, if data misuse occurs, report on cybercrime.gov.in.",
            "Re-issue authenticator/2FA on your new device using recovery codes; treat SMS-OTP as compromised until the SIM is re-secured.",
            "For next time: strong screen lock, biometrics, automatic backup, Find My on, and an encrypted backup of recovery codes.",
        ],
    ),
}


@skill(
    ability_id="0563",
    name="incident_guide",
    description=(
        "Calm step-by-step playbooks for identity theft, account recovery, "
        "suspected hacks, evidence preservation, cybercrime reporting "
        "(cybercrime.gov.in / 1930), bank fraud, SIM swap, and lost devices. "
        "Covers 0563-0570."
    ),
    triggers=[
        "my identity was stolen",
        "my account was hacked",
        "i think i've been hacked",
        "how do i report cybercrime",
        "bank fraud help",
        "i lost my phone",
    ],
    parameters={
        "type": "object",
        "properties": {
            "topic": {
                "type": "string",
                "enum": ["identity_theft", "account_recovery", "suspected_hack",
                         "preserve_evidence", "cybercrime_report", "bank_fraud",
                         "sim_swap", "lost_device"],
            },
            "detail": {
                "type": "string",
                "description": "Optional brief detail about what happened.",
            },
        },
        "required": ["topic"],
        "additionalProperties": False,
    },
    permissions=["system"],
    risk="safe",
    idempotent=True,
)
def incident_guide(params, ctx):
    try:
        topic = _c_str(params, "topic").lower()
        guide = _C_INCIDENT_GUIDES.get(topic)
        if guide is None:
            return _guide(
                "Incident guide — what happened?",
                ["identity_theft, account_recovery, suspected_hack, preserve_evidence,",
                 "cybercrime_report, bank_fraud, sim_swap, or lost_device.",
                 "Money moving right now in India? Call 1930 first, then your bank."],
                data={"topics": sorted(_C_INCIDENT_GUIDES.keys())},
            )
        title, steps = guide
        return _guide(title, list(steps), data={"topic": topic})
    except Exception as exc:
        return _fail("Incident guide could not load: " + str(exc)[:200])


# --- 6. Threat intel (0508, 0573, 0574) --------------------------------------

_C_MALWARE_EXPLAIN = {
    "ransomware": "Encrypts your files (and hunts backups) and demands payment for the key. Signs: files renamed/unopenable, ransom note, mass file changes. Do: disconnect from network, don't pay (no guarantee, funds crime), preserve the note, restore from clean offline backups, report on cybercrime.gov.in. Prevent: offline/immutable backups, patching, least privilege.",
    "trojan": "Disguises itself as legitimate software (cracked apps, fake installers) and then opens the door to more malware. Do: remove via antivirus, change passwords from a clean device, consider clean reinstall for sensitive machines. Prevent: official sources only.",
    "infostealer": "Silently steals saved passwords, cookies/session tokens, autofill and crypto wallets, often sold to other criminals. Signs may be none — later account takeovers are the clue. Do: from a clean device change passwords, revoke sessions, enable 2FA everywhere important. Prevent: password manager, avoid pirated software, keep browser/OS updated.",
    "stealer": "See infostealer: steals credentials, cookies and wallet data for resale/reuse. Change passwords and revoke sessions from a clean device; enable 2FA.",
    "rat": "Remote Access Trojan: gives an attacker live control — screen, files, webcam, keystrokes. Do: disconnect, preserve evidence, clean reinstall is safest, change all credentials from another device. Prevent: patch, don't run unknown attachments/installers.",
    "worm": "Self-spreads across networks/drives without needing you to run it each time, exploiting unpatched services or weak shares. Do: isolate affected machines, patch, segment the network. Prevent: automatic updates, firewall, disable unused sharing.",
    "rootkit": "Hides itself and other malware deep in the OS, sometimes firmware, making detection/removal hard. Do: offline antivirus scan; clean reinstall from official media is often the trustworthy fix. Prevent: Secure Boot, patching, trusted downloads.",
    "keylogger": "Records keystrokes (passwords, messages) and sends them out. Do: assume typed secrets are exposed — change them from a clean device, enable 2FA, remove/reinstall. Prevent: updates, least privilege, password manager autofill reduces typing.",
    "cryptominer": "Uses your CPU/GPU to mine cryptocurrency for someone else. Signs: fans roaring, slowness, high power use. Do: find and remove the source (often a trojan or browser script), scan fully. Prevent: updates, ad/script blocking, official downloads.",
    "botnet": "A network of infected devices controlled remotely for spam, DDoS, or fraud. Your device may be a soldier without obvious signs. Do: scan/clean or reinstall, patch router/IoT, change default passwords. Prevent: updates + unique passwords on every connected device.",
    "spyware": "Monitors activity, location, messages or calls covertly. Stalkerware is spyware installed by someone known to the victim — safety planning matters; consider specialist help and a clean device before removing it. Do: preserve evidence if safe, seek trusted support, factory reset/reinstall.",
    "stalkerware": "Spyware used for intimate-partner surveillance. Removing it can alert the installer — prioritise personal safety, use a safe device to seek help, and consider specialist organisations/police before acting.",
    "wiper": "Destroys data/systems outright rather than ransoming it. Do: isolate, restore from offline backups, report. Prevent: segmented, tested, offline backups.",
    "loader": "A first-stage dropper whose job is to fetch and install the real payload (stealer, ransomware, RAT). Finding a loader means assume more arrived — full scan, credential rotation, consider reinstall.",
    "emotet": "Historically a spam-delivered loader/botnet that dropped other malware and stole mail for further phishing. Treat detection as a serious compromise: isolate, rotate credentials from a clean device, consider reinstall.",
    "qakbot": "Historically a banking trojan turned loader for ransomware crews, spread via hijacked email threads. Treat as serious compromise: isolate, rotate credentials, hunt for follow-on payloads.",
    "redline": "A widely sold infostealer that grabs browser passwords, cookies and wallets. Assume saved credentials/sessions are stolen: rotate from a clean device, revoke sessions, enable 2FA.",
    "lockbit": "A ransomware brand/affiliate operation known for encrypting and threatening to leak stolen data. Isolate immediately, preserve evidence, don't negotiate alone — involve police/insurer/professionals, restore from clean backups.",
    "cobalt strike": "A legitimate red-team tool frequently abused by criminals for command-and-control after initial access. Its presence outside an authorised test means an intruder is likely hands-on: isolate and treat as a full incident.",
}


@skill(
    ability_id="0508",
    name="threat_intel",
    description=(
        "Explain malware types/families, look up CVEs via the NVD API, or get "
        "honest guidance on tracking threat news (no invented headlines). "
        "Covers 0508, 0573, 0574."
    ),
    triggers=[
        "what does this malware do",
        "look up this cve",
        "explain this vulnerability",
        "latest security threats",
        "threat news",
    ],
    parameters={
        "type": "object",
        "properties": {
            "mode": {
                "type": "string",
                "enum": ["malware_explain", "threat_news", "cve_lookup"],
            },
            "query": {
                "type": "string",
                "description": "Malware name/type, CVE ID, or product/keyword to look up.",
            },
        },
        "required": ["mode"],
        "additionalProperties": False,
    },
    permissions=["network"],
    risk="safe",
    idempotent=True,
)
def threat_intel(params, ctx):
    try:
        mode = _c_str(params, "mode").lower()
        query = _c_str(params, "query")

        if mode == "malware_explain":
            lowered = query.lower()
            matched = [name for name in sorted(_C_MALWARE_EXPLAIN, key=len, reverse=True)
                       if name in lowered]
            if matched:
                name = matched[0]
                text = _C_MALWARE_EXPLAIN[name]
                return _ok(
                    "%s: %s" % (name.title(), text.split(". ")[0] + "."),
                    display="## Malware explainer — %s\n\n%s\n\n_General education, not a diagnosis of your device. "
                            "If your antivirus flagged something, quarantine it, note the exact detection name, "
                            "and follow the suspected-hack guide._" % (name.title(), text),
                    data={"malware": name, "explanation": text},
                )
            return _guide(
                "Malware explainer — which type?",
                ["Ask about: " + ", ".join(sorted(_C_MALWARE_EXPLAIN.keys())) + ".",
                 "If an antivirus alert named something else, give me the exact detection name and I'll explain the family/type it resembles.",
                 "General rule: quarantine first, note the name/path, don't run the file to 'see what happens'."],
                data={"known": sorted(_C_MALWARE_EXPLAIN.keys())},
            )

        if mode == "threat_news":
            return _guide(
                "Threat news — where the real signal is",
                ["I don't have a live news feed configured, so I won't invent headlines.",
                 "Authoritative sources to check: CERT-In advisories (cert-in.org.in), CISA Known Exploited Vulnerabilities catalog (cisa.gov/known-exploited-vulnerabilities-catalog), and your OS/browser/vendor security bulletins.",
                 "For a specific flaw, use threat_intel mode 'cve_lookup' with a CVE ID or product name — that queries the NVD live.",
                 "What actually protects you this week: install pending OS/browser updates, review 2FA on email/banking, verify backups restore, and be extra sceptical of urgent payment/OTP requests.",
                 "Recent-CVE note: new CVEs are published daily; severity alone isn't urgency — prioritise flaws in software you run that are known-exploited (CISA KEV) and internet-facing."],
                data={"mode": mode, "live_feed": False},
            )

        if mode == "cve_lookup":
            if not query:
                return _fail("Give me a CVE ID (like CVE-2024-3094) or a product keyword to look up.")
            if re.fullmatch(r"(?i)CVE-\d{4}-\d{4,}", query):
                url = ("https://services.nvd.nist.gov/rest/json/cves/2.0?cveId="
                       + urllib.parse.quote(query.upper()))
            else:
                url = ("https://services.nvd.nist.gov/rest/json/cves/2.0?keywordSearch="
                       + urllib.parse.quote(query) + "&resultsPerPage=5")
            ssrf_error = _check_public_url(url)
            if ssrf_error:
                return _fail("I won't fetch that address: " + str(ssrf_error))
            payload = _https_get_json(url, headers={"User-Agent": "Sunday-Security/1.0"})
            if not isinstance(payload, dict) or not payload.get("vulnerabilities"):
                return _guide(
                    "CVE lookup came back empty",
                    ["The NVD API may be unreachable, rate-limited (no API key), or have no match for \"%s\"." % query[:120],
                     "Check manually at nvd.nist.gov (search the CVE ID or product).",
                     "Meanwhile: update the affected product to the vendor's fixed version, and check CISA's Known Exploited Vulnerabilities catalog for active exploitation.",
                     "I won't guess a severity or description offline — a wrong CVE summary is worse than none."],
                    data={"mode": mode, "query": query, "results": []},
                )
            results = []
            for item in payload["vulnerabilities"][:5]:
                cve = (item or {}).get("cve") or {}
                description = ""
                for desc in cve.get("descriptions") or []:
                    if desc.get("lang") == "en":
                        description = desc.get("value", "")
                        break
                score = severity = None
                metrics = cve.get("metrics") or {}
                for key in ("cvssMetricV31", "cvssMetricV30", "cvssMetricV2"):
                    entries = metrics.get(key) or []
                    if entries:
                        data = entries[0].get("cvssData") or {}
                        score = data.get("baseScore")
                        severity = data.get("baseSeverity") or entries[0].get("baseSeverity")
                        break
                references = [ref.get("url") for ref in (cve.get("references") or [])[:5]
                              if ref.get("url")]
                results.append({
                    "id": cve.get("id"), "published": cve.get("published"),
                    "last_modified": cve.get("lastModified"),
                    "description": description[:1000],
                    "cvss_score": score, "severity": severity,
                    "references": references,
                })
            first = results[0]
            speech = "%s%s: %s" % (
                first.get("id") or query,
                (" (CVSS %s %s)" % (first["cvss_score"], first["severity"] or ""))
                if first.get("cvss_score") is not None else "",
                (first.get("description") or "No English description in NVD.")[:220],
            )
            lines = ["## CVE lookup — %s" % query, ""]
            for result in results:
                lines += [
                    "### %s%s" % (result["id"],
                                   " — CVSS %s (%s)" % (result["cvss_score"], result["severity"])
                                   if result["cvss_score"] is not None else ""),
                    "- Published: %s · Last modified: %s" % (result["published"], result["last_modified"]),
                    "- %s" % (result["description"] or "No description."),
                ]
                if result["references"]:
                    lines.append("- References: " + ", ".join(result["references"][:3]))
                lines.append("")
            lines.append("_Source: NIST National Vulnerability Database. Patch via the vendor's fixed release; check CISA KEV for known exploitation._")
            return _ok(speech, display="\n".join(lines),
                       data={"mode": mode, "query": query, "results": results})

        return _fail("Use mode malware_explain, threat_news, or cve_lookup.")
    except Exception as exc:
        return _fail("Threat intel could not finish: " + str(exc)[:200])


# --- 7. Access control (0583, 0584, 0585, 0587, 0588) ------------------------

@skill(
    ability_id="0583",
    name="access_control",
    description=(
        "Honest status of Sunday's access controls: voice lock and PIN "
        "(not implemented — setup guidance), confirmation guard, permission "
        "model, and a kill-switch flag. Covers 0583, 0584, 0585, 0587, 0588."
    ),
    triggers=[
        "is voice lock on",
        "set up a pin for risky actions",
        "how do confirmations work",
        "what permissions do you have",
        "kill switch stop everything",
    ],
    parameters={
        "type": "object",
        "properties": {
            "mode": {
                "type": "string",
                "enum": ["voice_lock_status", "pin_status", "confirmation_status",
                         "permissions", "kill_switch"],
            }
        },
        "required": ["mode"],
        "additionalProperties": False,
    },
    permissions=["system"],
    risk="confirm",
    idempotent=True,
)
def access_control(params, ctx):
    try:
        mode = _c_str(params, "mode").lower()

        if mode == "voice_lock_status":
            return _needs_setup(
                "Voice lock (speaker verification) is not implemented in Sunday yet — "
                "I won't pretend unknown voices are refused.",
                ["Current protection instead: risky/dangerous actions require explicit approval (confirmation guard / HUD), so a stray voice alone should not trigger them.",
                 "To build voice lock properly: enrol the owner's voice with several samples, use a speaker-embedding model with a tuned threshold, add liveness/replay checks, and always keep a non-voice fallback (PIN/HUD) for illness, noise, or false rejects.",
                 "Store voice templates locally and encrypted; never upload raw enrolment audio.",
                 "Until then, keep the microphone muted when not in use and treat anyone within earshot as able to issue safe commands."],
            )
        if mode == "pin_status":
            return _needs_setup(
                "A PIN gate for risky actions is not implemented yet — no PIN is currently asked or stored.",
                ["Current protection instead: confirmation guard / HUD approval for confirm and dangerous actions.",
                 "To add a PIN safely: collect it via a masked HUD field (never spoken aloud), store only a salted slow hash (e.g. Argon2/bcrypt) or the OS credential store, rate-limit attempts with lockout, and require it only for confirm/dangerous actions.",
                 "Provide a recovery path that doesn't weaken security (e.g. re-authenticate at the PC).",
                 "Never store a plaintext PIN in config, logs, or memory files."],
            )
        if mode == "confirmation_status":
            speech = ("Confirmation guard: safe actions run directly, confirm actions ask first, "
                      "and dangerous actions need HUD approval — a bare spoken 'yes' does not "
                      "self-approve a dangerous action.")
            return _ok(speech, display=(
                "## Confirmation guard\n\n"
                "- **safe** — read-only or easily reversible: runs immediately.\n"
                "- **confirm** — changes state (lock screen, kill switch, writes): asks for approval first.\n"
                "- **dangerous** — destructive/irreversible: requires explicit HUD approval; "
                "a bare spoken \"yes\" is not enough, so recordings or bystanders can't approve.\n"
                "- Approvals are scoped to the specific action shown, not a blanket unlock."
            ), data={"mode": mode, "implemented": True})
        if mode == "permissions":
            speech = ("Permission model: tools declare permissions and a risk level; file access "
                      "is scoped, commands are allowlisted, and network fetches are SSRF-checked.")
            return _ok(speech, display=(
                "## Sunday permission model\n\n"
                "- Each skill declares **permissions** (e.g. network, filesystem, system) and a **risk** level (safe / confirm / dangerous).\n"
                "- **Filesystem:** only scoped/approved folders; paths outside scope are refused.\n"
                "- **Commands:** fixed allowlisted argv only — no free-form shell from voice input.\n"
                "- **Network:** HTTPS only for fetches, public-URL/SSRF checks before connecting, short timeouts, capped reads.\n"
                "- **Secrets:** never echoed back; scans report locations with values redacted.\n"
                "- **Approvals:** confirm/dangerous actions need explicit approval (HUD for dangerous); see confirmation_status.\n"
                "- Not yet implemented: voice lock and PIN gate — ask for their status for honest setup steps."
            ), data={"mode": mode,
                     "risk_levels": ["safe", "confirm", "dangerous"]})
        if mode == "kill_switch":
            flag = _storage(ctx) / "kill_switch.flag"
            try:
                flag.parent.mkdir(parents=True, exist_ok=True)
                flag.write_text(
                    json.dumps({
                        "stopped_at": _c_now_utc().isoformat(),
                        "reason": "kill_switch requested via access_control",
                    }),
                    encoding="utf-8",
                )
            except Exception as exc:
                return _fail("Could not write the kill-switch flag: " + str(exc)[:160]
                             + ". Close Sunday manually to stop it.")
            speech = ("Kill switch engaged: stop flag written. Components that poll the flag "
                      "will halt; restart Sunday (which clears the flag) to resume.")
            return _ok(speech, display=(
                "## Kill switch engaged\n\n"
                "- Stop flag: `%s`\n"
                "- Sunday components that check this flag before acting will refuse new actions.\n"
                "- Honest limits: a flag cannot interrupt an already-running external process; "
                "if something is still running, close Sunday / end its process in Task Manager.\n"
                "- To resume: restart Sunday — startup clears the flag — or delete the flag file manually."
                % flag
            ), data={"mode": mode, "flag_file": str(flag), "engaged": True})

        return _fail("Use voice_lock_status, pin_status, confirmation_status, permissions, or kill_switch.")
    except Exception as exc:
        return _fail("Access control could not finish: " + str(exc)[:200])


# --- 8. Screen privacy (0592, 0593, 0594, 0595) ------------------------------

@skill(
    ability_id="0592",
    name="screen_privacy",
    description=(
        "Lock the PC now, clear the clipboard, or get guides for lock timer, "
        "proximity lock, and screen-share privacy. Covers 0592-0595."
    ),
    triggers=[
        "lock my pc now",
        "clear my clipboard",
        "lock screen when i walk away",
        "privacy mode for screen sharing",
        "proximity lock setup",
    ],
    parameters={
        "type": "object",
        "properties": {
            "mode": {
                "type": "string",
                "enum": ["lock_now", "lock_timer_guide", "proximity_guide",
                         "share_mode_guide", "clear_clipboard"],
            }
        },
        "required": ["mode"],
        "additionalProperties": False,
    },
    permissions=["system"],
    risk="confirm",
    idempotent=True,
)
def screen_privacy(params, ctx):
    try:
        mode = _c_str(params, "mode").lower()

        if mode == "lock_now":
            if not _is_windows():
                return _guide(
                    "Lock now (non-Windows)",
                    ["macOS: Control+Command+Q, or Apple menu → Lock Screen.",
                     "Linux (GNOME): Super+L; KDE: Meta+L. Exact keys vary by desktop.",
                     "I only run the lock command automatically on Windows."],
                    data={"mode": mode, "locked": False},
                )
            rc, out = _run_allowlisted(
                ["rundll32.exe", "user32.dll,LockWorkStation"], timeout=8)
            if rc == 0:
                return _ok("Locking your PC now.", data={"mode": mode, "locked": True})
            return _fail("Lock command did not succeed (exit %s). Press Win+L to lock manually. %s"
                         % (rc, str(out or "")[:120]))

        if mode == "clear_clipboard":
            if not _is_windows():
                return _guide(
                    "Clear clipboard (non-Windows)",
                    ["macOS: copy an empty string (e.g. in Terminal: printf '' | pbcopy), or copy any harmless text.",
                     "Linux: copy harmless text, or use your clipboard manager's clear action.",
                     "Also clear clipboard history if enabled (it may retain the secret)."],
                    data={"mode": mode, "cleared": False},
                )
            rc, out = _run_allowlisted(
                ["powershell.exe", "-NoProfile", "-Command", "Set-Clipboard ''"],
                timeout=8)
            if rc == 0:
                return _ok(
                    "Clipboard cleared. If Windows clipboard history (Win+V) is on, "
                    "clear it there too — it can retain copied passwords.",
                    data={"mode": mode, "cleared": True})
            return _fail("Could not clear the clipboard (exit %s). Copy some harmless text instead. %s"
                         % (rc, str(out or "")[:120]))

        if mode == "lock_timer_guide":
            return _guide(
                "Screen lock timer — set it up",
                ["Fastest habit: Win+L every time you stand up. No timer beats that.",
                 "Windows: Settings → Accounts → Sign-in options → set 'Require sign-in' to 'Every time' / shortest option.",
                 "Settings → Personalisation → Lock screen → Screen timeout settings: set screen-off to 2-5 minutes on battery and plugged in.",
                 "Classic screen saver lock: search 'screen saver', enable one, tick 'On resume, display logon screen', set wait to 3-5 minutes.",
                 "Check Settings → Privacy / Power so 'sleep' also requires sign-in on wake.",
                 "Test it: wait for the timeout and confirm a password/PIN/Hello is required."],
                data={"mode": mode},
            )
        if mode == "proximity_guide":
            return _guide(
                "Proximity lock (Dynamic Lock) — guide",
                ["Windows Dynamic Lock locks the PC shortly after your paired phone's Bluetooth signal disappears.",
                 "Pair your phone: Settings → Bluetooth & devices → Add device, and pair it with the PC.",
                 "Enable: Settings → Accounts → Sign-in options → Dynamic lock → tick 'Allow Windows to automatically lock your device when you're away'.",
                 "Honest limits: it can take ~30-60 seconds, Bluetooth range varies, and a phone left nearby won't lock. It's a safety net, not a replacement for Win+L.",
                 "Test: walk away with the phone and confirm the PC locks; adjust by keeping the phone on your person.",
                 "Sunday does not implement its own proximity sensing — this uses Windows' built-in feature."],
                data={"mode": mode, "implemented_by": "windows_dynamic_lock"},
            )
        if mode == "share_mode_guide":
            return _guide(
                "Screen-share privacy mode — checklist",
                ["Share a single window/app, not the whole desktop, whenever the meeting tool allows.",
                 "Turn on Do Not Disturb / Focus (Win+A quick settings) so message previews don't pop up mid-share.",
                 "Close or minimise: email, chat, password manager, banking, personal tabs; use a clean browser profile/window for demos.",
                 "Hide bookmarks bar and check tab titles; rename or close files with sensitive names.",
                 "Check the tray/taskbar and desktop icons for anything private; a separate virtual desktop (Win+Tab) for presenting helps.",
                 "After sharing, clear the clipboard if you copied anything sensitive (screen_privacy clear_clipboard).",
                 "Sunday can't hide other apps' windows for you — this is a manual checklist, by design."],
                data={"mode": mode},
            )
        return _fail("Use lock_now, lock_timer_guide, proximity_guide, share_mode_guide, or clear_clipboard.")
    except Exception as exc:
        return _fail("Screen privacy could not finish: " + str(exc)[:200])


# --- 9. Threat model helper (0549) -------------------------------------------

_C_SURFACE_KEYWORDS = {
    "web/API": ("website", "web", "api", "server", "http", "app online", "saas", "portal"),
    "accounts/login": ("login", "account", "password", "auth", "user", "signup", "otp"),
    "payments/money": ("payment", "bank", "upi", "money", "wallet", "card", "billing"),
    "file upload/storage": ("upload", "file", "document", "photo", "storage", "backup"),
    "database/personal data": ("database", "data", "records", "customer", "student", "patient", "health"),
    "IoT/camera/device": ("camera", "iot", "device", "router", "smart", "sensor", "cctv"),
    "mobile app": ("mobile", "android", "ios", "phone app"),
    "email/messaging": ("email", "message", "chat", "whatsapp", "notification"),
    "AI/LLM feature": ("ai", "llm", "chatbot", "model", "assistant", "agent"),
    "home network/Wi-Fi": ("wifi", "wi-fi", "home network", "lan", "broadband"),
    "children/family": ("child", "kid", "family", "parent", "school"),
}


@skill(
    ability_id="0549",
    name="threat_model_helper",
    description=(
        "Build a STRIDE-lite threat model for an asset the user owns: likely "
        "threats per category, tailored by detected surfaces, with "
        "mitigations. Covers 0549 (security tutor)."
    ),
    triggers=[
        "threat model my app",
        "what could go wrong with my website",
        "stride threat model",
        "help me think about security risks",
    ],
    parameters={
        "type": "object",
        "properties": {
            "asset": {
                "type": "string",
                "description": "What to protect, e.g. 'my college project web app with student logins'.",
            },
            "context": {
                "type": "string",
                "description": "Optional extra context: users, data, where it runs.",
            },
        },
        "required": ["asset"],
        "additionalProperties": False,
    },
    permissions=["system"],
    risk="safe",
    idempotent=True,
)
def threat_model_helper(params, ctx):
    try:
        asset = _c_str(params, "asset")
        context = _c_str(params, "context")
        if not asset:
            return _fail("Tell me what asset to threat-model, e.g. 'my web app with user logins and payments'.")
        haystack = (asset + " " + context).lower()
        surfaces = [name for name, words in _C_SURFACE_KEYWORDS.items()
                    if any(word in haystack for word in words)]
        surface_text = ", ".join(surfaces) if surfaces else "general system"

        rows = [
            ("Spoofing (pretending to be someone)",
             "Attacker impersonates a user/admin, especially via %s." % surface_text,
             "Unique passwords + 2FA, secure session cookies (Secure/HttpOnly/SameSite), verify unusual requests out-of-band."),
            ("Tampering (changing data/code)",
             "Data or code altered in transit or at rest (inputs, uploads, updates).",
             "HTTPS everywhere, input validation, parameterised queries, signed updates, file-integrity baselines, least-privilege write access."),
            ("Repudiation (denying actions)",
             "'I never did that' — no trustworthy record of who did what.",
             "Audit logs with timestamps (append-only where possible), unique accounts (no shared logins), protect logs from tampering."),
            ("Information disclosure (leaks)",
             "Personal/secret data exposed via %s, backups, logs, or verbose errors." % surface_text,
             "Encrypt in transit/at rest, minimise data collected, redact secrets from logs, scoped access, security headers, tested backup handling."),
            ("Denial of service (knocking it offline)",
             "Flooding, resource exhaustion, or a single point of failure takes it down.",
             "Rate limiting, timeouts/caps on inputs, caching/CDN where apt, monitoring + alerts, backups and a restore plan you've rehearsed."),
            ("Elevation of privilege (becoming admin)",
             "A normal user/attacker gains admin powers via broken access control or unpatched flaws.",
             "Authorise every request server-side, least privilege by default, patch promptly, separate admin accounts, review permissions regularly."),
        ]
        priorities = [
            "Patch and auto-update everything in the stack; most real breaches use known flaws.",
            "Unique passwords + 2FA on every admin/email/banking account protecting this asset.",
            "Backups that are offline/immutable and restore-tested.",
            "Least privilege: daily accounts and services get only the access they need.",
            "Logging + a one-page incident plan (who to call, how to revoke access, cybercrime.gov.in / 1930 for fraud in India).",
        ]
        if "payments/money" in surfaces:
            priorities.insert(0, "Never handle raw card data yourself — use a PCI-compliant payment provider; reconcile transactions and alert on anomalies.")
        if "children/family" in surfaces:
            priorities.insert(0, "Privacy by default for minors: collect the minimum data, no public profiles, parental controls and reporting paths.")
        if "AI/LLM feature" in surfaces:
            priorities.insert(0, "Treat model input/output as untrusted: prompt-injection defences, tool allowlists, approval gates for state-changing actions, no secrets in prompts/logs.")
        if "IoT/camera/device" in surfaces:
            priorities.insert(0, "Change default device passwords, disable remote access you don't need, segment IoT onto a guest VLAN/SSID, update firmware.")

        speech = ("Threat model for %s: detected surfaces are %s. "
                  "Top priority: %s" % (asset[:120], surface_text, priorities[0]))
        lines = [
            "## Threat model (STRIDE-lite) — %s" % asset[:160],
            "",
            "Detected surfaces: %s" % surface_text,
            "",
            "| Category | Likely threat | Mitigation |",
            "|---|---|---|",
        ]
        for category, threat, mitigation in rows:
            lines.append("| %s | %s | %s |" % (category, threat, mitigation))
        lines += ["", "### Prioritised actions"]
        lines += ["%d. %s" % (i + 1, item) for i, item in enumerate(priorities)]
        lines += ["", "_A starting model for systems you own — revisit it whenever the asset, users, or data change._"]
        return _ok(speech, display="\n".join(lines), data={
            "asset": asset, "surfaces": surfaces,
            "rows": [{"category": c, "threat": t, "mitigation": m} for c, t, m in rows],
            "priorities": priorities,
        })
    except Exception as exc:
        return _fail("Threat model could not finish: " + str(exc)[:200])
