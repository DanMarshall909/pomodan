"""Pomodan entry point.

Usage:
    python app.py                   Background mode: tray icon + scheduler.
    python app.py --short           Fire a short break popup now.
    python app.py --long            Fire a long break popup now.
    python app.py --plan            Run the day-planner prompt.
    python app.py --reflect         Run the daily-reflect prompt (end-of-day retro).
    python app.py --startup         Show the session-start goals popup.
    python app.py --test            Alias for --long (manual testing).
    python app.py --dry-run-coach TYPE   Run a prompt, print result, no popup.

Prerequisites:
    - Python 3.10+
    - Claude Code CLI (`claude`) on PATH
    - Run `python setup.py` once to install deps and create ~/.pomodan/.
"""

from __future__ import annotations

import argparse
import sys
import threading
import time
from pathlib import Path

APP_ENTRY = Path(__file__).resolve()
sys.path.insert(0, str(APP_ENTRY.parent))  # allow `from pomodan import ...`

from pomodan import config as config_mod
from pomodan import coach, plan as plan_mod, popup, scheduler, session_log, tray
from pomodan.platform_shim import acquire_singleton


def _run_coach(
    cfg,
    prompt_name: str,
    extra_cli_args: list[str] | None = None,
) -> tuple[str, str]:
    """Run a prompt through claude -p. Returns (briefing, error)."""
    result = coach.run(cfg, prompt_name, extra_cli_args=extra_cli_args)
    session_log.log(cfg, {
        "event": "coach_run",
        "prompt": prompt_name,
        "ok": result.ok,
        "error": result.error,
        "briefing_words": len(result.text.split()),
    })
    if result.ok:
        return result.text, ""
    return result.text, result.error


def cmd_short(cfg) -> None:
    # Short-break is a pure text-generation prompt — no tools needed.
    # `--tools ""` strips Claude Code's tool definitions from the system prompt,
    # which trims a few K of tokens per call.
    raw, err = _run_coach(cfg, "short-break", extra_cli_args=["--tools", ""])
    if err:
        popup.show_break(cfg, "short", briefing=raw, coach_error=err)
        return

    log_bullet, briefing = coach.split_log_and_message(raw)
    if log_bullet:
        plan = plan_mod.DailyPlan(cfg.paths.plan_file)
        if plan.load():
            entry = log_bullet if log_bullet.lstrip().startswith("-") else f"- {log_bullet}"
            plan.add_log(entry)
    popup.show_break(cfg, "short", briefing=briefing or raw, coach_error="")


def cmd_long(cfg) -> None:
    briefing, err = _run_coach(cfg, "long-break")
    popup.show_break(cfg, "long", briefing=briefing, coach_error=err)


def cmd_plan(cfg) -> None:
    briefing, err = _run_coach(cfg, "day-planner")
    # Day planner writes DAILY-PLAN.md as a side-effect; popup just summarises.
    popup.show_break(cfg, "startup", briefing=briefing, coach_error=err)


def cmd_reflect(cfg) -> None:
    briefing, err = _run_coach(cfg, "daily-reflect")
    # Daily reflect writes a draft to ai-rules/drafts/ as a side-effect; popup summarises.
    popup.show_break(cfg, "startup", briefing=briefing, coach_error=err)


def cmd_startup(cfg) -> None:
    briefing, err = _run_coach(cfg, "standup")
    popup.show_break(cfg, "startup", briefing=briefing, coach_error=err)


def cmd_popup_only(cfg, kind: str) -> int:
    """Open the popup without firing the coach. For UI iteration."""
    if kind not in {"short", "long", "startup"}:
        print(f"Unknown popup type: {kind}. Use short | long | startup.", file=sys.stderr)
        return 2
    popup.show_break(cfg, kind, briefing="", coach_error="(popup-only mode — no coach)")
    return 0


def cmd_dry_run_coach(cfg, kind: str) -> int:
    mapping = {
        "short": "short-break",
        "long": "long-break",
        "plan": "day-planner",
        "reflect": "daily-reflect",
    }
    # Mirror per-prompt CLI args from the real cmd_* paths so dry-run measures
    # the same configuration that runs in production.
    extra_args_map = {
        "short": ["--tools", ""],
    }
    name = mapping.get(kind)
    if not name:
        print(f"Unknown coach type: {kind}. Use short | long | plan | reflect.", file=sys.stderr)
        return 2
    result = coach.run(cfg, name, extra_cli_args=extra_args_map.get(kind))
    if result.ok:
        print(result.text)
        return 0
    print(f"[error] {result.error}", file=sys.stderr)
    if result.text:
        print("--- partial stdout ---", file=sys.stderr)
        print(result.text, file=sys.stderr)
    return 1


def cmd_background(cfg) -> None:
    """Tray icon + scheduler. Single instance only."""
    lock = acquire_singleton()
    if lock is None:
        print("Pomodan is already running.")
        return

    print("Pomodan started.")
    print(f"  Plan file:   {cfg.paths.plan_file}")
    print(f"  Code dir:    {cfg.paths.code_dir}")
    print(f"  Claude logs: {cfg.paths.claude_projects_dir}")
    print(f"  Short breaks: minutes {cfg.schedule.short_break_minutes} "
          f"of each hour {cfg.schedule.work_hour_start}-{cfg.schedule.work_hour_end}")
    print(f"  Long breaks:  {cfg.schedule.long_break_hours} at "
          f":{cfg.schedule.long_break_minute:02d}")
    print(f"  Day planner:  {cfg.schedule.day_planner_hour:02d}:"
          f"{cfg.schedule.day_planner_minute:02d} "
          f"({'weekdays only' if cfg.schedule.day_planner_weekdays_only else 'every day'})")
    print(f"  Daily reflect: {cfg.schedule.daily_reflect_hour:02d}:"
          f"{cfg.schedule.daily_reflect_minute:02d} "
          f"({'weekdays only' if cfg.schedule.daily_reflect_weekdays_only else 'every day'})")
    print("Right-click the tray icon for options.\n")

    # Scheduler thread
    t = threading.Thread(
        target=scheduler.run,
        args=(cfg, APP_ENTRY),
        daemon=True,
    )
    t.start()

    # Tray on main thread (blocks)
    icon = tray.create(APP_ENTRY)
    try:
        icon.run()
    finally:
        lock.release()


def parse_args(argv: list[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(prog="pomodan", description="ADHD-friendly pomodoro coach.")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--short", action="store_true", help="Fire short-break popup now.")
    mode.add_argument("--long", action="store_true", help="Fire long-break popup now.")
    mode.add_argument("--plan", action="store_true", help="Run the day-planner prompt.")
    mode.add_argument("--reflect", action="store_true", help="Run the daily-reflect prompt.")
    mode.add_argument("--startup", action="store_true", help="Show session-start goals popup.")
    mode.add_argument("--test", action="store_true", help="Alias for --long.")
    mode.add_argument("--popup-only", metavar="TYPE",
                      choices=["short", "long", "startup"],
                      help="Open the popup without firing the coach (UI iteration).")
    mode.add_argument("--dry-run-coach", metavar="TYPE",
                      choices=["short", "long", "plan", "reflect"],
                      help="Print coach output to stdout without opening a popup.")
    return parser.parse_args(argv)


def main() -> int:
    args = parse_args(sys.argv[1:])

    try:
        cfg = config_mod.load()
    except FileNotFoundError as e:
        print(f"[error] {e}", file=sys.stderr)
        return 2

    if args.popup_only:
        return cmd_popup_only(cfg, args.popup_only)
    if args.dry_run_coach:
        return cmd_dry_run_coach(cfg, args.dry_run_coach)
    if args.short:
        cmd_short(cfg); return 0
    if args.long or args.test:
        cmd_long(cfg); return 0
    if args.plan:
        cmd_plan(cfg); return 0
    if args.reflect:
        cmd_reflect(cfg); return 0
    if args.startup:
        cmd_startup(cfg); return 0

    cmd_background(cfg)
    return 0


if __name__ == "__main__":
    sys.exit(main())
