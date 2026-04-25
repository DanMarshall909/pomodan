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


def _path_to_slug(p: Path) -> str:
    """Convert a Windows absolute Path to its Claude project slug (e.g. C--code-tour-store)."""
    drive_letter = p.drive[0]
    rest = "-".join(p.parts[1:])
    return (drive_letter + "--" + rest).replace(" ", "-")


def _build_slug_map(code_dir: Path) -> dict[str, Path]:
    """Map Claude slug names → Windows repo paths for all .claude subprojects."""
    result: dict[str, Path] = {}
    if not code_dir.is_dir():
        return result
    for subdir in code_dir.iterdir():
        if not subdir.is_dir() or not (subdir / ".claude").is_dir():
            continue
        slug = _path_to_slug(subdir)
        result[slug] = subdir
        alt = slug[0].swapcase() + slug[1:]
        result.setdefault(alt, subdir)
    return result


def _recent_sessions(claude_projects_dir: Path, code_dir: Path, window_minutes: int = 90) -> str:
    """Return a formatted list of recently-active JSONL sessions for template injection."""
    cutoff = _dt.datetime.now().timestamp() - window_minutes * 60
    entries: list[tuple[float, Path]] = []
    if not claude_projects_dir.is_dir():
        return "(claude projects dir not found)"
    for folder in claude_projects_dir.iterdir():
        if not folder.is_dir():
            continue
        jsonl_files = sorted(folder.glob("*.jsonl"), key=lambda p: p.stat().st_mtime, reverse=True)
        if not jsonl_files:
            continue
        newest = jsonl_files[0]
        if newest.stat().st_mtime >= cutoff:
            entries.append((newest.stat().st_mtime, newest))
    if not entries:
        return "(no sessions active in the last 90 minutes)"
    entries.sort(reverse=True)
    slug_map = _build_slug_map(code_dir)
    lines = []
    for _, jsonl in entries[:3]:
        folder_name = jsonl.parent.name
        repo = slug_map.get(folder_name)
        repo_label = str(repo) if repo else folder_name
        lines.append(f"- JSONL: `{jsonl}`  (repo: `{repo_label}`)")
    return "\n".join(lines)


def _code_projects(code_dir: Path, claude_projects_dir: Path) -> str:
    """List all .claude subprojects under code_dir with their JSONL dirs."""
    if not code_dir.is_dir():
        return "(code_dir not found)"
    lines = []
    for subdir in sorted(code_dir.iterdir(), key=lambda p: p.name.lower()):
        if not subdir.is_dir() or not (subdir / ".claude").is_dir():
            continue
        slug = _path_to_slug(subdir)
        jsonl_dir: Path | None = None
        for variant in (slug, slug[0].swapcase() + slug[1:]):
            candidate = claude_projects_dir / variant
            if candidate.is_dir():
                jsonl_dir = candidate
                break
        if jsonl_dir:
            lines.append(f"- `{subdir}` → JSONL: `{jsonl_dir}`")
        else:
            lines.append(f"- `{subdir}` (no Claude session history)")
    return "\n".join(lines) if lines else "(no Claude projects found)"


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
        "recent_sessions": _recent_sessions(cfg.paths.claude_projects_dir, cfg.paths.code_dir),
        "code_projects": _code_projects(cfg.paths.code_dir, cfg.paths.claude_projects_dir),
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
