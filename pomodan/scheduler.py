"""Background scheduler loop. Polls every 30s and fires popups at the right times.

Each trigger (short / long / day-planner) spawns a subprocess — that way the
pywebview popup lives in its own process and the scheduler keeps running.
"""

from __future__ import annotations

import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path

from .config import Config
from .silence import is_silenced


def _launch(app_entry: Path, flag: str) -> None:
    """Launch a popup as a child process. No console window on Windows."""
    creationflags = 0
    if sys.platform == "win32":
        creationflags = getattr(subprocess, "CREATE_NO_WINDOW", 0)

    subprocess.Popen(
        [sys.executable, str(app_entry), flag],
        creationflags=creationflags,
        close_fds=True,
    )


def run(cfg: Config, app_entry: Path) -> None:
    """Blocking loop. Call from a daemon thread."""
    last_key: str | None = None
    last_planner_date: str | None = None
    last_reflect_date: str | None = None

    while True:
        now = datetime.now()
        h = now.hour
        m = now.minute
        key = f"{h}:{m}"
        today = now.date().isoformat()

        try:
            # Day planner (once per day at the configured time)
            if (h == cfg.schedule.day_planner_hour
                    and m == cfg.schedule.day_planner_minute
                    and last_planner_date != today):
                if not cfg.schedule.day_planner_weekdays_only or now.weekday() < 5:
                    last_planner_date = today
                    _launch(app_entry, "--plan")

            # Daily reflect (once per day at the configured time)
            if (h == cfg.schedule.daily_reflect_hour
                    and m == cfg.schedule.daily_reflect_minute
                    and last_reflect_date != today):
                if not cfg.schedule.daily_reflect_weekdays_only or now.weekday() < 5:
                    last_reflect_date = today
                    _launch(app_entry, "--reflect")

            # Break schedule (only within work hours, and not silenced)
            if (cfg.schedule.work_hour_start <= h < cfg.schedule.work_hour_end
                    and key != last_key
                    and not is_silenced()):
                # Long break takes priority
                if (h in cfg.schedule.long_break_hours
                        and m == cfg.schedule.long_break_minute):
                    last_key = key
                    _launch(app_entry, "--long")
                elif m in cfg.schedule.short_break_minutes:
                    # Don't fire short break right before a long break in the same hour
                    long_in_this_hour = h in cfg.schedule.long_break_hours
                    long_soon = (long_in_this_hour
                                 and m == 0
                                 and cfg.schedule.long_break_minute < 10)
                    if not long_soon:
                        last_key = key
                        _launch(app_entry, "--short")
        except Exception as e:
            # Never let a transient error kill the scheduler
            print(f"[scheduler] error: {e}", flush=True)

        time.sleep(30)
