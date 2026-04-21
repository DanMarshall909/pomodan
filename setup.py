"""One-shot installer.

    python setup.py            # full install: deps, config, startup, sanity check
    python setup.py --check    # verify deps and claude CLI without writing anything
    python setup.py --uninstall  # remove startup registration (keeps ~/.pomodan/)

Idempotent — safe to re-run.
"""

from __future__ import annotations

import argparse
import shutil
import subprocess
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent
APP_ENTRY = REPO_ROOT / "app.py"


def _print_step(msg: str) -> None:
    print(f"==> {msg}")


def _print_ok(msg: str) -> None:
    print(f"    ok: {msg}")


def _print_warn(msg: str) -> None:
    print(f"    warn: {msg}")


def _print_err(msg: str) -> None:
    print(f"    error: {msg}", file=sys.stderr)


def check_python() -> bool:
    _print_step("Checking Python version")
    v = sys.version_info
    if v < (3, 10):
        _print_err(f"Python 3.10+ required. Found {v.major}.{v.minor}.{v.micro}")
        return False
    _print_ok(f"Python {v.major}.{v.minor}.{v.micro}")
    return True


def install_deps() -> bool:
    _print_step("Installing Python dependencies")
    req = REPO_ROOT / "requirements.txt"
    if not req.exists():
        _print_err(f"requirements.txt missing at {req}")
        return False
    cmd = [sys.executable, "-m", "pip", "install", "-r", str(req)]
    try:
        proc = subprocess.run(cmd, capture_output=True, text=True)
    except Exception as e:
        _print_err(str(e))
        return False
    if proc.returncode != 0:
        _print_err(proc.stderr.strip() or "pip install failed")
        return False
    _print_ok("requirements.txt installed")
    return True


def ensure_config() -> bool:
    _print_step("Creating ~/.pomodan/ and user config")
    # Import after deps are installed (tomli is needed on py<3.11).
    sys.path.insert(0, str(REPO_ROOT))
    from pomodan import config as config_mod
    try:
        path = config_mod.ensure_user_config()
    except Exception as e:
        _print_err(str(e))
        return False
    _print_ok(f"Config ready at {path}")
    return True


def check_claude_cli() -> bool:
    _print_step("Checking Claude Code CLI")
    sys.path.insert(0, str(REPO_ROOT))
    from pomodan import config as config_mod
    from pomodan import coach

    try:
        cfg = config_mod.load()
    except FileNotFoundError as e:
        _print_err(str(e))
        return False

    ok, info = coach.check_cli(cfg)
    if not ok:
        _print_warn(f"Claude Code CLI not found ({info}).")
        print(
            "\n    Install it from: https://docs.claude.com/en/docs/claude-code\n"
            "    Then re-run: python setup.py --check\n"
        )
        return False
    _print_ok(f"claude CLI: {info}")
    return True


def register_startup() -> bool:
    _print_step("Registering login startup")
    sys.path.insert(0, str(REPO_ROOT))
    from pomodan.platform_shim import register_startup as reg
    ok, msg = reg(APP_ENTRY)
    if ok:
        _print_ok(msg)
    else:
        _print_warn(msg)
    return ok


def unregister_startup() -> None:
    _print_step("Removing login startup")
    sys.path.insert(0, str(REPO_ROOT))
    from pomodan.platform_shim import unregister_startup as unreg
    ok, msg = unreg()
    if ok:
        _print_ok(msg)
    else:
        _print_warn(msg)


def print_next_steps() -> None:
    from pomodan import config as config_mod
    cfg = config_mod.load()
    sep = "-" * 60
    print()
    print(sep)
    print("Setup complete.")
    print()
    print(f"Config:        {config_mod.USER_CONFIG_FILE}")
    print(f"Plan file:     {cfg.paths.plan_file}")
    print(f"Prompts dir:   {cfg.paths.prompts_dir}")
    print()
    print("Try it now:")
    print(f"  {sys.executable} {APP_ENTRY} --dry-run-coach short")
    print(f"  {sys.executable} {APP_ENTRY} --plan")
    print(f"  {sys.executable} {APP_ENTRY}          # start tray + scheduler")
    print()
    print("Pomodan will launch automatically at your next login.")
    print(sep)


def main() -> int:
    parser = argparse.ArgumentParser(prog="setup", description="Pomodan installer.")
    parser.add_argument("--check", action="store_true",
                        help="Verify Python + claude CLI only. No writes.")
    parser.add_argument("--uninstall", action="store_true",
                        help="Remove login startup. Keeps ~/.pomodan/ config.")
    parser.add_argument("--no-startup", action="store_true",
                        help="Skip login startup registration.")
    args = parser.parse_args()

    if args.uninstall:
        unregister_startup()
        return 0

    if args.check:
        if not check_python(): return 1
        if not check_claude_cli(): return 1
        print("\n✓ Checks passed.")
        return 0

    if not check_python():
        return 1
    if not install_deps():
        return 1
    if not ensure_config():
        return 1

    # CLI check is a warning, not a hard failure — setup still succeeds.
    check_claude_cli()

    if not args.no_startup:
        register_startup()

    print_next_steps()
    return 0


if __name__ == "__main__":
    sys.exit(main())
