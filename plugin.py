"""Command interface used by the Omarchy widget."""

import os
import shutil
import subprocess
import sys
from pathlib import Path

from core.wallpaper import playback as backend
from core.steam import library
from core.steam import downloads as steam_download
from core.steam import auth as steam_signin
from core.config import ConfigError


def main():
    action = sys.argv[1] if len(sys.argv) > 1 else ""
    config = Path(os.environ.get("XDG_CONFIG_HOME", Path.home() / ".config")) / "omarchy/steam-wallpaper.json"
    state = Path(os.environ.get("XDG_STATE_HOME", Path.home() / ".local/state")) / "omarchy/kaba4ok.live-wallpaper"
    if action == "dependencies":
        for program in ("python", "curl", "inotifywait"):
            if not shutil.which(program):
                print(program)
        return 0
    if action == "list":
        sys.argv = ["library.py", str(config), "list"]
        library.main()
        return 0
    if action == "steam-session":
        userfile = state / "steam-user"
        try:
            if userfile.stat().st_size:
                print(userfile.stat().st_mtime_ns)
        except FileNotFoundError:
            pass
        return 0
    if action == "download":
        return steam_download.download(str(config), sys.argv[2] if len(sys.argv) > 2 else "")
    if action == "steam-signin":
        return steam_signin.signin(str(config))
    if action in {"status", "apply", "toggle"}:
        return backend.Wallpaper(backend.load_settings(config)).run(action, sys.argv[2] if len(sys.argv) > 2 else "")
    return 2


if __name__ == "__main__":
    try:
        sys.exit(main())
    except backend.MissingRenderer:
        sys.exit(6)
    except ConfigError as error:
        print(f"Configuration error: {error}", file=sys.stderr)
        sys.exit(9)
    except (OSError, UnicodeError, ValueError, RuntimeError, KeyError, EOFError, subprocess.SubprocessError) as error:
        print(f"Plugin error: {error}", file=sys.stderr)
        sys.exit(1)
