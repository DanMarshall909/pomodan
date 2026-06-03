"""System tray icon — manual trigger + quit."""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

from .silence import silence_for, unsilence
from .platform_shim import open_file
from .config import USER_CONFIG_FILE


def _launch(app_entry: Path, flag: str) -> None:
    creationflags = 0
    if sys.platform == "win32":
        creationflags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    subprocess.Popen(
        [sys.executable, str(app_entry), flag],
        creationflags=creationflags,
        close_fds=True,
    )


def create(app_entry: Path):
    """Create (but don't run) the tray icon. Caller runs icon.run() on main thread."""
    from PIL import Image, ImageDraw
    import pystray

    img = Image.new("RGBA", (64, 64), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)
    draw.ellipse([8, 8, 56, 56], fill="#10b981")
    draw.ellipse([22, 22, 42, 42], fill="#0f172a")

    def on_short(icon, item): _launch(app_entry, "--short")
    def on_long(icon, item): _launch(app_entry, "--long")
    def on_plan(icon, item): _launch(app_entry, "--plan")
    def on_reflect(icon, item): _launch(app_entry, "--reflect")
    def on_startup(icon, item): _launch(app_entry, "--startup")
    def on_silence_30(icon, item): silence_for(30)
    def on_silence_60(icon, item): silence_for(60)
    def on_silence_120(icon, item): silence_for(120)
    def on_unsilence(icon, item): unsilence()
    def on_open_config(icon, item): open_file(USER_CONFIG_FILE)
    def on_quit(icon, item):
        icon.stop()
        os._exit(0)

    icon = pystray.Icon(
        "pomodan",
        img,
        "Pomodan",
        menu=pystray.Menu(
            pystray.MenuItem("Short Break Now", on_short),
            pystray.MenuItem("Long Break Now", on_long),
            pystray.Menu.SEPARATOR,
            pystray.MenuItem("Plan Today", on_plan),
            pystray.MenuItem("Reflect Now", on_reflect),
            pystray.MenuItem("Goals Check", on_startup),
            pystray.Menu.SEPARATOR,
            pystray.MenuItem("Silence", pystray.Menu(
                pystray.MenuItem("30 minutes", on_silence_30),
                pystray.MenuItem("1 hour", on_silence_60),
                pystray.MenuItem("2 hours", on_silence_120),
                pystray.Menu.SEPARATOR,
                pystray.MenuItem("Unsilence", on_unsilence),
            )),
            pystray.Menu.SEPARATOR,
            pystray.MenuItem("Open Config", on_open_config),
            pystray.MenuItem("Quit", on_quit),
        ),
    )
    return icon
