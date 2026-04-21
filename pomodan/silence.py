"""Silence / snooze helpers. Writes a timestamp file; scheduler checks before firing."""

from __future__ import annotations

from datetime import datetime, timedelta
from pathlib import Path

_SILENCE_FILE = Path.home() / ".pomodan" / "silenced_until"


def silence_for(minutes: int) -> None:
    until = datetime.now() + timedelta(minutes=minutes)
    _SILENCE_FILE.write_text(until.isoformat())


def is_silenced() -> bool:
    if not _SILENCE_FILE.exists():
        return False
    try:
        until = datetime.fromisoformat(_SILENCE_FILE.read_text().strip())
        if datetime.now() < until:
            return True
        _SILENCE_FILE.unlink(missing_ok=True)
    except Exception:
        pass
    return False


def unsilence() -> None:
    _SILENCE_FILE.unlink(missing_ok=True)
