"""Append-only JSONL session history. One file per day at ~/.pomodan/sessions/."""

from __future__ import annotations

import datetime
import json

from .config import Config


def log(cfg: Config, record: dict) -> None:
    sessions_dir = cfg.paths.plan_dir / "sessions"
    sessions_dir.mkdir(exist_ok=True)
    today = datetime.date.today().isoformat()
    path = sessions_dir / f"{today}.jsonl"
    record.setdefault("timestamp", datetime.datetime.now().isoformat(timespec="seconds"))
    with path.open("a", encoding="utf-8") as f:
        f.write(json.dumps(record) + "\n")
