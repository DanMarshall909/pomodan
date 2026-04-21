# CLAUDE.md

Guidance for Claude Code when working in this repo.

## What this is

Pomodan — a self-contained ADHD-friendly pomodoro break coach. Cross-platform Python app with a tray icon, scheduler, and pywebview popups. Coaching is delegated to Claude Code CLI (`claude -p`) invoked as a subprocess. No Claude Desktop / Cowork dependency.

## Running

```bash
python setup.py                         # First run: install deps, create ~/.pomodan/, register startup
python app.py                           # Tray + scheduler
python app.py --short|--long|--plan     # Fire a popup now
python app.py --dry-run-coach long      # Run the prompt, print output, no popup
python app.py --startup                 # Session-start goals popup
```

## Architecture

Everything lives under `pomodan/` as a package. `app.py` is a thin entry point that parses CLI flags and delegates.

- **`pomodan/config.py`** — Loads `~/.pomodan/config.toml` into a `Config` dataclass. `ensure_user_config()` (called by setup.py) copies `config.example.toml` on first run. Expands `~` and env vars in paths.

- **`pomodan/plan.py`** — `DailyPlan` reads and appends to `DAILY-PLAN.md`. Parses the markdown block table, classifies tasks into Eisenhower quadrants (Q1–Q4) via `QUADRANTS` keyword dict.

- **`pomodan/coach.py`** — Wraps `claude -p`. `load_prompt()` loads `prompts/<name>.md` and substitutes `{{ plan_file }}`, `{{ code_dir }}`, `{{ claude_projects_dir }}`, `{{ user_name }}`, `{{ now_hm }}`, `{{ today_long }}`. `run()` pipes the rendered prompt into `claude` via stdin, returns a `CoachResult` with ok/text/error.

- **`pomodan/platform_shim.py`** — Cross-platform helpers: `play_notification_sound`, `acquire_singleton` (filelock at `~/.pomodan/pomodan.lock`), `open_file`, `register_startup`/`unregister_startup` (Windows Startup folder .bat, macOS LaunchAgent plist, Linux systemd --user unit).

- **`pomodan/popup.py`** — pywebview popup. `show_break(cfg, type, briefing, coach_error)` opens `break.html` with a `BreakAPI` js_api bridge. The popup renders the coach briefing text at the top of the screen.

- **`pomodan/scheduler.py`** — Polling loop. Checks every 30s; fires `--short`, `--long`, or `--plan` via `subprocess.Popen`.

- **`pomodan/tray.py`** — pystray icon with Short/Long/Plan/Startup/Quit menu.

- **`break.html`** — Single-file popup UI. New `.briefing` section renders the coach text above the nudge + block grid.

- **`prompts/*.md`** — The three coach prompts (short-break, long-break, day-planner). Written for Claude Code CLI running natively — they reference absolute paths directly, not Cowork mounts.

## Data flow (break trigger)

```
scheduler.run() fires --long
  → subprocess: python app.py --long
    → coach.run(cfg, "long-break")
      → load prompt, render template vars
      → subprocess: claude -p --dangerously-skip-permissions  (stdin = prompt)
        → Claude reads ~/.claude/projects/*/*.jsonl, git state, DAILY-PLAN.md
        → Claude writes to DAILY-PLAN.md, returns briefing text
    → popup.show_break(cfg, "long", briefing=text)
      → break.html renders briefing + progress + recalibration buttons
    → user clicks button → BreakAPI.respond() appends log to DAILY-PLAN.md
```

## Key details

- **Plan location**: `~/.pomodan/DAILY-PLAN.md` (configurable via `[paths].plan_dir`). No longer relative to app.py.
- **Claude CLI args**: `extra_args = ["--dangerously-skip-permissions"]` by default so automated runs don't pause on tool approvals.
- **Timezone**: `[schedule].timezone` in config. Default is system local. Schedule hours/minutes are interpreted in that zone.
- **Single instance**: `filelock` at `~/.pomodan/pomodan.lock`. Tray mode refuses to start if already held.
- **Startup registration**: platform-specific. Windows → `.bat` in `shell:startup`. macOS → LaunchAgent plist. Linux → systemd --user unit.
- **No test suite** — smoke test via `python setup.py --check` and `python app.py --dry-run-coach TYPE`.

## Editing prompts

Prompts are plain markdown in `prompts/`. They use `{{ var }}` substitution handled by `coach._render` (not Jinja — just regex). Available vars: `plan_file`, `plan_dir`, `code_dir`, `claude_projects_dir`, `user_name`, `user_short_name`, `now_iso`, `now_hm`, `today_long`.

To override prompts without editing the repo: set `[paths].prompts_dir` in config to a local folder with `short-break.md`, `long-break.md`, `day-planner.md`.

## Legacy files

`start.bat`, `start_hidden.vbs`, `__pycache__/` — leftovers from the pre-package layout. Gitignored. Safe to delete.
