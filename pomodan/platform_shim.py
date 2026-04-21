"""Cross-platform helpers: notification sound, single-instance lock,
login-startup registration, file opener.

All platform branching lives here so the rest of the app stays clean.
"""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

from filelock import FileLock, Timeout


# ── Notification sound ───────────────────────────────────────────────

def play_notification_sound(sound_path: str = "") -> None:
    """Play a notification sound. Uses sound_path if given, else system default."""
    try:
        if sys.platform == "win32":
            import winsound  # stdlib on Windows
            if sound_path and Path(sound_path).exists():
                winsound.PlaySound(sound_path, winsound.SND_FILENAME | winsound.SND_ASYNC)
            else:
                winsound.MessageBeep(winsound.MB_ICONASTERISK)
            return
        if sys.platform == "darwin":
            # macOS: use the built-in afplay + a known system sound.
            for candidate in ("/System/Library/Sounds/Glass.aiff",
                              "/System/Library/Sounds/Ping.aiff"):
                if Path(candidate).exists():
                    subprocess.Popen(
                        ["afplay", candidate],
                        stdout=subprocess.DEVNULL,
                        stderr=subprocess.DEVNULL,
                    )
                    return
            return
        # Linux / other — try paplay (PulseAudio) then aplay (ALSA).
        for cmd, path in [
            ("paplay", "/usr/share/sounds/freedesktop/stereo/complete.oga"),
            ("aplay", "/usr/share/sounds/alsa/Front_Center.wav"),
        ]:
            if Path(path).exists():
                subprocess.Popen([cmd, path],
                                 stdout=subprocess.DEVNULL,
                                 stderr=subprocess.DEVNULL)
                return
    except Exception:
        pass


# ── Single-instance lock ─────────────────────────────────────────────

def acquire_singleton(lock_name: str = "pomodan.lock") -> FileLock | None:
    """Return a held FileLock or None if another instance has it."""
    lock_dir = Path.home() / ".pomodan"
    lock_dir.mkdir(parents=True, exist_ok=True)
    lock = FileLock(str(lock_dir / lock_name), timeout=0)
    try:
        lock.acquire()
        return lock
    except Timeout:
        return None


# ── File opener (for the "Updating goals" response) ──────────────────

def open_file(path: Path) -> None:
    """Open a file in the user's default editor/viewer."""
    path_str = str(path)
    try:
        if sys.platform == "win32":
            os.startfile(path_str)  # type: ignore[attr-defined]
        elif sys.platform == "darwin":
            subprocess.Popen(["open", path_str])
        else:
            subprocess.Popen(["xdg-open", path_str])
    except Exception:
        pass


# ── Login startup registration ───────────────────────────────────────

def _python_interp_for_background() -> str:
    """Pick the interpreter that won't flash a console on Windows."""
    if sys.platform == "win32":
        pyw = Path(sys.executable).with_name("pythonw.exe")
        if pyw.exists():
            return str(pyw)
    return sys.executable


def register_startup(app_entry: Path) -> tuple[bool, str]:
    """Configure the OS to launch `app_entry` at user login.

    Returns (ok, human_message).
    """
    interp = _python_interp_for_background()
    if sys.platform == "win32":
        return _register_windows(interp, app_entry)
    if sys.platform == "darwin":
        return _register_macos(interp, app_entry)
    return _register_linux(interp, app_entry)


def unregister_startup() -> tuple[bool, str]:
    if sys.platform == "win32":
        return _unregister_windows()
    if sys.platform == "darwin":
        return _unregister_macos()
    return _unregister_linux()


# ----- Windows: Startup shortcut via a .bat in shell:startup -----

_WINDOWS_STARTUP_NAME = "Pomodan.bat"


def _windows_startup_dir() -> Path:
    # %APPDATA%\Microsoft\Windows\Start Menu\Programs\Startup
    appdata = os.environ.get("APPDATA", "")
    return Path(appdata) / "Microsoft" / "Windows" / "Start Menu" / "Programs" / "Startup"


def _register_windows(interp: str, app_entry: Path) -> tuple[bool, str]:
    startup_dir = _windows_startup_dir()
    if not startup_dir.exists():
        return False, f"Startup folder missing: {startup_dir}"
    bat = startup_dir / _WINDOWS_STARTUP_NAME
    # Quote the paths that may contain spaces.
    bat.write_text(
        "@echo off\r\n"
        f'start "" "{interp}" "{app_entry}"\r\n',
        encoding="utf-8",
    )
    return True, f"Startup shortcut written to {bat}"


def _unregister_windows() -> tuple[bool, str]:
    bat = _windows_startup_dir() / _WINDOWS_STARTUP_NAME
    if bat.exists():
        bat.unlink()
        return True, f"Removed {bat}"
    return True, "No startup shortcut found (nothing to remove)"


# ----- macOS: launchd plist in ~/Library/LaunchAgents -----

_MACOS_LABEL = "dev.pomodan.app"


def _macos_plist_path() -> Path:
    return Path.home() / "Library" / "LaunchAgents" / f"{_MACOS_LABEL}.plist"


def _register_macos(interp: str, app_entry: Path) -> tuple[bool, str]:
    plist_path = _macos_plist_path()
    plist_path.parent.mkdir(parents=True, exist_ok=True)
    plist = f"""<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN"
  "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
  <key>Label</key><string>{_MACOS_LABEL}</string>
  <key>ProgramArguments</key>
  <array>
    <string>{interp}</string>
    <string>{app_entry}</string>
  </array>
  <key>RunAtLoad</key><true/>
  <key>KeepAlive</key><false/>
  <key>StandardOutPath</key><string>{Path.home()}/.pomodan/stdout.log</string>
  <key>StandardErrorPath</key><string>{Path.home()}/.pomodan/stderr.log</string>
</dict>
</plist>
"""
    plist_path.write_text(plist, encoding="utf-8")
    # Attempt to load it immediately; ignore failure (user can `launchctl load` later).
    try:
        subprocess.run(["launchctl", "unload", str(plist_path)],
                       capture_output=True, check=False)
        subprocess.run(["launchctl", "load", str(plist_path)],
                       capture_output=True, check=False)
    except Exception:
        pass
    return True, f"LaunchAgent written to {plist_path}"


def _unregister_macos() -> tuple[bool, str]:
    plist_path = _macos_plist_path()
    if plist_path.exists():
        try:
            subprocess.run(["launchctl", "unload", str(plist_path)],
                           capture_output=True, check=False)
        except Exception:
            pass
        plist_path.unlink()
        return True, f"Removed {plist_path}"
    return True, "No LaunchAgent found (nothing to remove)"


# ----- Linux: systemd --user service -----

_LINUX_UNIT = "pomodan.service"


def _linux_unit_path() -> Path:
    return Path.home() / ".config" / "systemd" / "user" / _LINUX_UNIT


def _register_linux(interp: str, app_entry: Path) -> tuple[bool, str]:
    unit_path = _linux_unit_path()
    unit_path.parent.mkdir(parents=True, exist_ok=True)
    unit = f"""[Unit]
Description=Pomodan break coach
After=graphical-session.target

[Service]
Type=simple
ExecStart={interp} {app_entry}
Restart=on-failure
Environment=PYTHONUNBUFFERED=1

[Install]
WantedBy=default.target
"""
    unit_path.write_text(unit, encoding="utf-8")
    # Enable + start if systemctl --user is available.
    try:
        subprocess.run(["systemctl", "--user", "daemon-reload"],
                       capture_output=True, check=False)
        subprocess.run(["systemctl", "--user", "enable", "--now", _LINUX_UNIT],
                       capture_output=True, check=False)
    except FileNotFoundError:
        return True, (
            f"Wrote {unit_path}, but systemctl not found. "
            "Enable it manually if you have a different init system."
        )
    return True, f"systemd user unit enabled: {unit_path}"


def _unregister_linux() -> tuple[bool, str]:
    unit_path = _linux_unit_path()
    if unit_path.exists():
        try:
            subprocess.run(["systemctl", "--user", "disable", "--now", _LINUX_UNIT],
                           capture_output=True, check=False)
        except FileNotFoundError:
            pass
        unit_path.unlink()
        return True, f"Removed {unit_path}"
    return True, "No systemd unit found (nothing to remove)"
