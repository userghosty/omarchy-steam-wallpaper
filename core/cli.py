"""Command interface used by the Omarchy widget."""

from core.errors import ExitCode

import os
import shutil
import subprocess
import sys
from pathlib import Path

from core.wallpaper import playback as backend
from core.steam import library
from core.steam import catalog
from core.steam import downloads as steam_download
from core.steam import auth as steam_signin
from core.config import ConfigError, load_settings
from core.paths import config_file, state_dir


def main():
    action = sys.argv[1] if len(sys.argv) > 1 else ""
    config = config_file()
    state = state_dir()
    if action == "dependencies":
        for program in ("python", "curl", "inotifywait"):
            if not shutil.which(program):
                print(program)
        return ExitCode.SUCCESS
    if action == "list":
        library.main([str(config), "list"])
        return ExitCode.SUCCESS
    if action == "catalog":
        catalog.main(sys.argv[2:4])
        return ExitCode.SUCCESS
    if action == "steam-session":
        userfile = state / "steam-user"
        try:
            if userfile.stat().st_size:
                print(userfile.stat().st_mtime_ns)
        except FileNotFoundError:
            pass
        return ExitCode.SUCCESS
    if action == "download":
        return steam_download.download(str(config), sys.argv[2] if len(sys.argv) > 2 else "")
    if action == "steam-signin":
        return steam_signin.signin(str(config))
    if action in {"status", "apply", "toggle"}:
        return backend.Wallpaper(load_settings(config)).run(action, sys.argv[2] if len(sys.argv) > 2 else "")
    return ExitCode.UNSUPPORTED


def run():
    try:
        sys.exit(main())
    except backend.MissingRenderer:
        sys.exit(ExitCode.RENDERER_MISSING)
    except ConfigError as error:
        print(f"Configuration error: {error}", file=sys.stderr)
        sys.exit(ExitCode.INVALID_CONFIG)
    except (OSError, UnicodeError, ValueError, RuntimeError, KeyError, EOFError, subprocess.SubprocessError) as error:
        print(f"Plugin error: {error}", file=sys.stderr)
        sys.exit(ExitCode.FAILURE)
