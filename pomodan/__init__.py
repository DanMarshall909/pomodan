"""Pomodan — a self-contained ADHD-friendly pomodoro break coach.

The package is a thin layer over Claude Code CLI. Breaks fire → we invoke
`claude -p` with a prompt → the briefing text comes back → we show it in a
popup. Nothing depends on Claude Desktop or Cowork.
"""

__version__ = "0.2.0"
