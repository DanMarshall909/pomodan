"""`claude -p` wrapper. Loads a prompt from disk, runs Claude Code headless,
returns the final text response.

The prompt markdown files are rendered as Jinja-lite templates — we substitute
`{{ plan_file }}`, `{{ code_dir }}`, `{{ claude_projects_dir }}`, `{{ user_name }}`,
`{{ now_iso }}` before sending to claude. No full Jinja dependency.
"""

from __future__ import annotations

import datetime as _dt
import os
import re
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

from .config import Config


@dataclass
class CoachResult:
    ok: bool
    text: str
    error: str = ""
    returncode: int = 0


def _render(template: str, context: dict[str, str]) -> str:
    """Minimal {{ key }} substitution with whitespace tolerance."""
    def sub(m: re.Match) -> str:
        key = m.group(1).strip()
        return str(context.get(key, m.group(0)))
    return re.sub(r"\{\{\s*([a-zA-Z_][a-zA-Z0-9_]*)\s*\}\}", sub, template)


def _context(cfg: Config, extra: dict[str, str] | None = None) -> dict[str, str]:
    now = _dt.datetime.now()
    ctx = {
        "plan_file": str(cfg.paths.plan_file),
        "plan_dir": str(cfg.paths.plan_dir),
        "code_dir": str(cfg.paths.code_dir),
        "claude_projects_dir": str(cfg.paths.claude_projects_dir),
        "user_name": cfg.user.name,
        "user_short_name": cfg.user.short_name,
        "now_iso": now.isoformat(timespec="seconds"),
        "now_hm": now.strftime("%H:%M"),
        "today_long": now.strftime("%A %d %B %Y").replace(" 0", " "),
    }
    if extra:
        ctx.update(extra)
    return ctx


def load_prompt(cfg: Config, name: str, context_extra: dict[str, str] | None = None) -> str:
    """Load `<prompts_dir>/<name>.md` and substitute template vars."""
    path = cfg.paths.prompts_dir / f"{name}.md"
    if not path.exists():
        raise FileNotFoundError(f"Prompt not found: {path}")
    return _render(path.read_text(encoding="utf-8"), _context(cfg, context_extra))


def run(cfg: Config, prompt_name: str, context_extra: dict[str, str] | None = None) -> CoachResult:
    """Invoke `claude -p "<prompt>"` and return the text result.

    The prompt is piped via stdin to avoid shell-arg length limits.
    Non-zero return codes → CoachResult.ok=False with stderr in .error.
    """
    try:
        prompt = load_prompt(cfg, prompt_name, context_extra)
    except FileNotFoundError as e:
        return CoachResult(ok=False, text="", error=str(e))

    cmd = [cfg.claude.command, "-p", *cfg.claude.extra_args]

    # On Windows, don't spawn a console window for the child.
    creationflags = 0
    if sys.platform == "win32":
        creationflags = getattr(subprocess, "CREATE_NO_WINDOW", 0)

    # Run from the user's code dir by default — that's what claude's project
    # context will be rooted at. Prompts can chdir/Bash wherever they need.
    cwd = cfg.paths.code_dir if cfg.paths.code_dir.exists() else None

    try:
        proc = subprocess.run(
            cmd,
            input=prompt,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=cfg.claude.timeout_seconds,
            cwd=str(cwd) if cwd else None,
            creationflags=creationflags,
        )
    except FileNotFoundError:
        return CoachResult(
            ok=False,
            text="",
            error=(
                f"Claude Code CLI not found at '{cfg.claude.command}'. "
                "Install it from https://docs.claude.com/en/docs/claude-code"
            ),
        )
    except subprocess.TimeoutExpired:
        return CoachResult(
            ok=False,
            text="",
            error=f"claude -p timed out after {cfg.claude.timeout_seconds}s",
        )

    if proc.returncode != 0:
        return CoachResult(
            ok=False,
            text=proc.stdout or "",
            error=proc.stderr.strip() or f"claude exited {proc.returncode}",
            returncode=proc.returncode,
        )

    return CoachResult(ok=True, text=proc.stdout.strip(), returncode=0)


def check_cli(cfg: Config) -> tuple[bool, str]:
    """Verify the claude CLI is present and responsive. Used by setup.py."""
    try:
        proc = subprocess.run(
            [cfg.claude.command, "--version"],
            capture_output=True,
            text=True,
            timeout=10,
        )
    except (FileNotFoundError, subprocess.TimeoutExpired) as e:
        return False, str(e)
    if proc.returncode != 0:
        return False, proc.stderr.strip() or "unknown error"
    return True, proc.stdout.strip()
