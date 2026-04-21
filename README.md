# Pomodan

An ADHD-friendly pomodoro break coach. Scheduled popups that read your Claude
Code session logs + git state and give you a specific, useful briefing about
what you've actually been doing — then ask how to recalibrate.

No Claude Desktop or Cowork dependency. Everything runs locally. The coaching
is done by the Claude Code CLI (`claude -p`) invoked as a subprocess.

## Install

```bash
git clone <this-repo> pomodan
cd pomodan
python setup.py
```

`setup.py` will:

1. Install Python dependencies from `requirements.txt`
2. Create `~/.pomodan/config.toml` (copied from `config.example.toml`)
3. Check that the `claude` CLI is on PATH
4. Register a login startup entry (Windows scheduled task folder, macOS LaunchAgent, or systemd --user service)
5. Print next steps

**Prerequisites:**
- Python 3.10+
- [Claude Code CLI](https://docs.claude.com/en/docs/claude-code) on PATH

## Run

```bash
python app.py                  # Tray icon + background scheduler (normal use)
python app.py --short          # Fire a short-break popup right now
python app.py --long           # Fire a long-break popup right now
python app.py --plan           # Generate today's DAILY-PLAN.md
python app.py --dry-run-coach long   # Print what the long-break coach would say
```

## How it works

Three things in `prompts/`:

- `short-break.md` — 2-3 min break, quick physical nudge + what you've been doing
- `long-break.md` — 10-15 min break, full 2-hour arc summary + recalibration question
- `day-planner.md` — morning plan generator

When a break fires, `app.py`:

1. Loads the matching prompt, substitutes `{{ plan_file }}`, `{{ code_dir }}`, `{{ claude_projects_dir }}` etc.
2. Runs `claude -p <prompt>` (headless). Claude reads your Claude Code JSONL logs, git state, and `DAILY-PLAN.md` — whatever the prompt tells it to.
3. Gets back the briefing text.
4. Opens the popup pre-populated with the briefing.
5. You click a response button → it gets logged in `DAILY-PLAN.md`.

## Config

`~/.pomodan/config.toml` controls paths, schedule, and the `claude` command. See `config.example.toml` for defaults.

Prompts can be overridden by setting `prompts_dir` in config to a local folder with your own versions. Otherwise the repo's `prompts/` directory is used.

## Files created at runtime

- `~/.pomodan/config.toml` — your config
- `~/.pomodan/DAILY-PLAN.md` — regenerated daily by the day-planner
- `~/.pomodan/pomodan.lock` — single-instance lock
- `~/.pomodan/stdout.log`, `stderr.log` — macOS LaunchAgent logs only

## Uninstall

```bash
python setup.py --uninstall
```

Removes login startup. Keeps `~/.pomodan/` (delete it manually if you want a clean slate).

## Troubleshooting

- **"Config not found"**: run `python setup.py` first.
- **"Claude Code CLI not found"**: install `claude` from the link above, or set `[claude].command` in config to an absolute path.
- **Coach briefing shows "offline"**: the `claude -p` invocation failed — check the error in the popup, or run `python app.py --dry-run-coach long` to see the full output.
