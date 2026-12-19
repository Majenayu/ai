"""Windows desktop notifications and audible alarm/reminder chimes."""

from __future__ import annotations

import base64
import html
import logging
import os
import subprocess
import threading


LOGGER = logging.getLogger("sunday.notify")

_POWERSHELL_AUMID = (
    r"{1AC14E77-02E7-4E5D-B744-2EB1AE5198B7}\WindowsPowerShell\v1.0\powershell.exe"
)


def play_alert_sound(*, rising: bool = False) -> bool:
    """Play an audible chime or gentle rising tone on Windows."""
    if os.name != "nt" or os.environ.get("SUNDAY_DISABLE_TOASTS") == "1":
        return False
    try:
        import winsound

        if rising:
            for freq, dur in ((440, 140), (523, 160), (659, 180), (784, 240)):
                winsound.Beep(freq, dur)
        else:
            winsound.MessageBeep(winsound.MB_ICONEXCLAMATION)
        return True
    except Exception:
        return False


def _run_ps(script: str) -> subprocess.CompletedProcess[str]:
    encoded = base64.b64encode(script.encode("utf-16le")).decode("ascii")
    creationflags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    return subprocess.run(
        [
            "powershell",
            "-NoProfile",
            "-NonInteractive",
            "-ExecutionPolicy",
            "Bypass",
            "-EncodedCommand",
            encoded,
        ],
        capture_output=True,
        text=True,
        timeout=8,
        creationflags=creationflags,
    )


def show_windows_toast(
    title: str,
    message: str,
    *,
    play_sound: bool = True,
    rising: bool = False,
    blocking: bool = False,
) -> bool:
    """Display a real Windows desktop notification without blocking the caller."""
    if os.name != "nt" or os.environ.get("SUNDAY_DISABLE_TOASTS") == "1":
        return False

    ps_title = (title or "Sunday Assistant").strip().replace("'", "''")[:120]
    ps_msg = (message or "").strip().replace("'", "''")[:300]
    tray_script = (
        "Add-Type -AssemblyName System.Windows.Forms\n"
        "Add-Type -AssemblyName System.Drawing\n"
        "$n = New-Object System.Windows.Forms.NotifyIcon\n"
        "$n.Icon = [System.Drawing.SystemIcons]::Information\n"
        f"$n.Text = '{ps_title[:60]}'\n"
        "$n.Visible = $true\n"
        f"$n.ShowBalloonTip(6000, '{ps_title}', '{ps_msg}', [System.Windows.Forms.ToolTipIcon]::Info)\n"
        "Start-Sleep -Seconds 2\n"
        "$n.Dispose()\n"
    )

    def _run() -> bool:
        if play_sound:
            play_alert_sound(rising=rising)
        try:
            proc = _run_ps(tray_script)
            if proc.returncode == 0:
                return True
            LOGGER.debug("Windows toast failed: %s", (proc.stderr or "").strip())
            return False
        except Exception as err:
            LOGGER.debug("Windows toast failed: %s", err)
            return False

    if blocking:
        return _run()
    threading.Thread(target=_run, daemon=True, name="sunday-toast").start()
    return True
