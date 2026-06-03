"""Config loader. Reads ~/.pomodan/config.toml, falling back to bundled defaults.

First-run UX: if ~/.pomodan/config.toml doesn't exist, we copy config.example.toml
from the repo. setup.py calls `ensure_user_config()` during install; runtime code
just calls `load()` which assumes the file already exists (setup.py is required).
"""

from __future__ import annotations

import os
import shutil
from dataclasses import dataclass, field
from pathlib import Path

try:
    import tomllib  # Python 3.11+
except ImportError:  # pragma: no cover
    import tomli as tomllib  # type: ignore


REPO_ROOT = Path(__file__).resolve().parent.parent
USER_CONFIG_DIR = Path.home() / ".pomodan"
USER_CONFIG_FILE = USER_CONFIG_DIR / "config.toml"
BUNDLED_CONFIG_TEMPLATE = REPO_ROOT / "config.example.toml"


def _expand(p: str) -> Path:
    """Expand ~ and environment variables, return a Path."""
    return Path(os.path.expandvars(os.path.expanduser(p))).resolve()


@dataclass
class Paths:
    plan_dir: Path
    code_dir: Path
    claude_projects_dir: Path
    prompts_dir: Path  # empty string in toml → REPO_ROOT / "prompts"
    notification_sound: str   # path to .wav file, or "" for system default beep
    break_end_sound: str      # played when the popup closes; "" for system default

    @property
    def plan_file(self) -> Path:
        return self.plan_dir / "DAILY-PLAN.md"


@dataclass
class Schedule:
    short_break_minutes: list[int]
    long_break_hours: list[int]
    long_break_minute: int
    day_planner_hour: int
    day_planner_minute: int
    day_planner_weekdays_only: bool
    daily_reflect_hour: int
    daily_reflect_minute: int
    daily_reflect_weekdays_only: bool
    work_hour_start: int
    work_hour_end: int
    timezone: str


@dataclass
class ClaudeSettings:
    command: str
    timeout_seconds: int
    extra_args: list[str] = field(default_factory=list)


@dataclass
class User:
    name: str
    short_name: str


@dataclass
class Config:
    paths: Paths
    schedule: Schedule
    claude: ClaudeSettings
    user: User

    @property
    def repo_root(self) -> Path:
        return REPO_ROOT


def ensure_user_config() -> Path:
    """Create ~/.pomodan and copy the template if the user config is missing.

    Returns the path to the user config file. Called by setup.py.
    """
    USER_CONFIG_DIR.mkdir(parents=True, exist_ok=True)
    if not USER_CONFIG_FILE.exists():
        if not BUNDLED_CONFIG_TEMPLATE.exists():
            raise FileNotFoundError(
                f"Bundled config template missing: {BUNDLED_CONFIG_TEMPLATE}"
            )
        shutil.copy(BUNDLED_CONFIG_TEMPLATE, USER_CONFIG_FILE)
    return USER_CONFIG_FILE


def load(config_path: Path | None = None) -> Config:
    """Load the user config. Raises if it doesn't exist — run setup.py first."""
    path = config_path or USER_CONFIG_FILE
    if not path.exists():
        raise FileNotFoundError(
            f"Config not found at {path}. Run `python setup.py` first."
        )

    with open(path, "rb") as f:
        raw = tomllib.load(f)

    p = raw.get("paths", {})
    s = raw.get("schedule", {})
    c = raw.get("claude", {})
    u = raw.get("user", {})

    prompts_raw = p.get("prompts_dir", "")
    prompts_dir = _expand(prompts_raw) if prompts_raw else REPO_ROOT / "prompts"

    paths = Paths(
        plan_dir=_expand(p.get("plan_dir", "~/.pomodan")),
        code_dir=_expand(p.get("code_dir", "~/code")),
        claude_projects_dir=_expand(p.get("claude_projects_dir", "~/.claude/projects")),
        prompts_dir=prompts_dir,
        notification_sound=str(p.get("notification_sound", "")),
        break_end_sound=str(p.get("break_end_sound", "")),
    )
    schedule = Schedule(
        short_break_minutes=list(s.get("short_break_minutes", [0, 30])),
        long_break_hours=list(s.get("long_break_hours", [11, 13, 15])),
        long_break_minute=int(s.get("long_break_minute", 7)),
        day_planner_hour=int(s.get("day_planner_hour", 9)),
        day_planner_minute=int(s.get("day_planner_minute", 0)),
        day_planner_weekdays_only=bool(s.get("day_planner_weekdays_only", True)),
        daily_reflect_hour=int(s.get("daily_reflect_hour", 17)),
        daily_reflect_minute=int(s.get("daily_reflect_minute", 0)),
        daily_reflect_weekdays_only=bool(s.get("daily_reflect_weekdays_only", True)),
        work_hour_start=int(s.get("work_hour_start", 9)),
        work_hour_end=int(s.get("work_hour_end", 17)),
        timezone=str(s.get("timezone", "local")),
    )
    claude = ClaudeSettings(
        command=str(c.get("command", "claude")),
        timeout_seconds=int(c.get("timeout_seconds", 180)),
        extra_args=list(c.get("extra_args", ["--dangerously-skip-permissions"])),
    )
    user = User(
        name=str(u.get("name", "Dan")),
        short_name=str(u.get("short_name", u.get("name", "Dan").split()[0])),
    )

    # Ensure plan_dir exists — it's where DAILY-PLAN.md gets written.
    paths.plan_dir.mkdir(parents=True, exist_ok=True)

    return Config(paths=paths, schedule=schedule, claude=claude, user=user)
