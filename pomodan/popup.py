"""pywebview popup. Shows the break screen with a pre-computed coach briefing.

The popup does not talk to Claude Code — by the time we get here, `coach.run()`
has already returned the briefing text. JS calls into BreakAPI.get_data() once
on load, then respond()/dismiss() to close.
"""

from __future__ import annotations

import json
import random
import re
from datetime import datetime
from pathlib import Path

from .config import Config
from .plan import DailyPlan, QUADRANTS, Task
from .platform_shim import play_notification_sound, open_file
from . import coach, session_log


def _parse_standup(text: str) -> dict | None:
    """Extract did/gonna/til from ---SECTION--- delimited standup output.

    Returns whatever sections matched; the browser renders only populated
    blocks, so a quiet-day standup with no TIL still surfaces.
    """
    sections = {}
    for key, label in [("did", "DID"), ("gonna", "GONNA"), ("til", "TIL")]:
        m = re.search(rf"---{label}---\s*([\s\S]+?)(?=---(?:DID|GONNA|TIL)---|$)", text)
        if m:
            sections[key] = m.group(1).strip()
    return sections or None


NUDGES = [
    "Stand up and stretch — arms overhead, hold for 10 seconds.",
    "Grab a glass of water. Hydration sharpens focus.",
    "Look at something 20+ feet away for 20 seconds. Eye reset.",
    "Roll your shoulders back, unclench your jaw, drop your tongue from the roof of your mouth.",
    "Three deep breaths — in for 4, hold for 4, out for 6.",
    "Walk to the kitchen and back. Movement clears mental fog.",
    "Neck rolls — slow circles both directions. Release the screen tension.",
    "Refill your water bottle. Future you says thanks.",
    "Open a window or step outside for 30 seconds of fresh air.",
    "Shake out your hands and wrists. They've been working hard.",
    "Stand up, touch your toes (or try). Wake up those hamstrings.",
    "Close your eyes for 30 seconds. Just breathe. No input.",
]


class BreakAPI:
    """Exposed to JavaScript inside the popup window."""

    def __init__(self, cfg: Config, break_type: str, briefing: str = "",
                 coach_error: str = ""):
        self.cfg = cfg
        self.break_type = break_type
        self.briefing = briefing
        self.coach_error = coach_error
        self.plan = DailyPlan(cfg.paths.plan_file)
        self._window = None

    def set_window(self, window) -> None:
        self._window = window

    def get_data(self) -> str:
        """Return all data the popup needs as a JSON blob."""
        self.plan.load()
        current, previous = self.plan.current_and_previous_block()
        progress = self.plan.progress()
        ended = previous or current
        quadrant = self.plan.classify(ended.task) if ended else "Q2"

        blocks_data = []
        for b in self.plan.blocks:
            if b.is_break:
                continue
            q = self.plan.classify(b.task)
            blocks_data.append({
                "number": b.number,
                "time": f"{b.start}–{b.end}",
                "task": b.task,
                "status": b.status,
                "quadrant": q,
                "quadrant_color": QUADRANTS[q]["color"],
            })

        standup = _parse_standup(self.briefing) if self.break_type == "startup" else None

        payload = {
            "break_type": self.break_type,
            "time": datetime.now().strftime("%H:%M"),
            "nudge": random.choice(NUDGES),
            "main_goal": self.plan.main_goal,
            "plan_loaded": self.plan.loaded,
            "progress": progress.__dict__,
            "blocks": blocks_data,
            "tasks": [{"text": t.text, "done": t.done} for t in self.plan.tasks],
            "supporting_tasks": self.plan.supporting_tasks,  # legacy, kept for any callers
            "briefing": self.briefing,
            "coach_error": self.coach_error,
            "standup": standup,
            "user_short_name": self.cfg.user.short_name,
            "ended_block": {
                "task": ended.task,
                "quadrant": quadrant,
                "quadrant_label": QUADRANTS[quadrant]["label"],
                "quadrant_color": QUADRANTS[quadrant]["color"],
            } if ended else None,
        }
        return json.dumps(payload)

    # ── Task panel mutations ───────────────────────────────────────────
    # Each returns the updated tasks list as JSON so the JS can re-render
    # without a full page reload.

    def _tasks_json(self) -> str:
        return json.dumps([{"text": t.text, "done": t.done} for t in self.plan.tasks])

    def toggle_task(self, index: int) -> str:
        self.plan.toggle_task(int(index))
        return self._tasks_json()

    def add_task(self, text: str) -> str:
        self.plan.add_task(text)
        return self._tasks_json()

    def move_task(self, index: int, direction: int) -> str:
        self.plan.move_task(int(index), int(direction))
        return self._tasks_json()

    def reorder_task(self, from_index: int, to_index: int) -> str:
        self.plan.reorder_task(int(from_index), int(to_index))
        return self._tasks_json()

    def remove_task(self, index: int) -> str:
        self.plan.remove_task(int(index))
        return self._tasks_json()

    def send_goal_message(self, message: str) -> str:
        """Run the goal-chat prompt with the user's message; return a short confirmation."""
        result = coach.run(self.cfg, "goal-chat", context_extra={"user_message": message})
        session_log.log(self.cfg, {
            "event": "goal_chat",
            "break_type": self.break_type,
            "user_message": message,
            "coach_reply": result.text,
            "ok": result.ok,
        })
        return result.text if result.ok else f"(error: {result.error})"

    def respond(self, choice: str) -> None:
        """User clicked a response button."""
        now = datetime.now().strftime("%H:%M")
        if self.plan.loaded:
            if self.break_type == "long":
                self.plan.add_log(
                    f"- **{now} LONG BREAK** — Recalibration: {choice}."
                )
            elif self.break_type == "startup":
                if choice == "Updating goals":
                    open_file(self.cfg.paths.plan_file)
                self.plan.add_log(f"- **{now} SESSION START** — {choice}.")
            else:
                self.plan.add_log(f"- **{now}** — Short break taken. {choice}")
        session_log.log(self.cfg, {
            "event": "break_response",
            "break_type": self.break_type,
            "choice": choice,
        })
        self._close()

    def dismiss(self) -> None:
        self._close()

    def _close(self) -> None:
        if self._window is not None:
            try:
                self._window.destroy()
            except Exception:
                pass


def show_break(cfg: Config, break_type: str, briefing: str = "",
               coach_error: str = "") -> None:
    """Open the popup window for the given break type."""
    import webview

    html_file = cfg.repo_root / "break.html"
    if not html_file.exists():
        print(f"Error: {html_file} not found", flush=True)
        return

    api = BreakAPI(cfg, break_type, briefing=briefing, coach_error=coach_error)

    titles = {
        "short": "Short Break",
        "long": "Long Break — Recharge",
        "startup": "Session Start — Goals Check",
    }
    title = titles.get(break_type, "Break")

    window = webview.create_window(
        title,
        str(html_file),
        js_api=api,
        width=1280,
        height=800,
        resizable=True,
        on_top=True,
        text_select=False,
        fullscreen=True,
    )
    api.set_window(window)

    play_notification_sound(cfg.paths.notification_sound)

    # edgechromium is the Windows WebView2 backend; on other platforms pywebview
    # auto-selects (Cocoa on macOS, GTK/Qt on Linux).
    import sys as _sys
    gui = "edgechromium" if _sys.platform == "win32" else None
    webview.start(gui=gui) if gui else webview.start()

    play_notification_sound(cfg.paths.break_end_sound)
