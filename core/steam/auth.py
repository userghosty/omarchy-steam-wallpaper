"""Interactive SteamCMD login, using the terminal for credentials."""

import fcntl
import os
import re
import subprocess
import sys
from pathlib import Path

from core.wallpaper import playback as backend
from core.steam.downloads import verify_license


def signin(config_path):
    settings = backend.load_settings(config_path)
    state = Path(os.environ.get("XDG_STATE_HOME", Path.home() / ".local/state")) / "omarchy/kaba4ok.live-wallpaper"
    os.umask(0o077)
    state.mkdir(parents=True, exist_ok=True)
    with (state / "download.lock").open("w") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            print("SteamCMD is unavailable or already in use.")
            return 1
        steamcmd = backend.find_tool(settings, "steamcmd", "steamcmd")
        if not steamcmd:
            print("SteamCMD is unavailable or already in use.")
            return 1
        user = input("Steam account login (the account that owns Wallpaper Engine): ")
        if not re.fullmatch(r"[A-Za-z0-9_.-]{2,64}", user) or user.lower() == "anonymous":
            print("Enter your Steam account login name.")
            return 1
        print("\nSteamCMD will ask for your password and Steam Guard if needed.\n", flush=True)
        env = {**os.environ, "LC_ALL": "C"}
        try:
            result = subprocess.run([steamcmd, "+@ShutdownOnFailedCommand", "1", "+login", user, "+quit"],
                                    cwd=state, env=env, timeout=300)
            code = verify_license(steamcmd, user, state, env) if result.returncode == 0 else 3
        except subprocess.TimeoutExpired:
            code = 3
        if code == 0:
            (state / "steam-user").write_text(user + "\n")
            print("\nWallpaper Engine license verified. Return to the catalog and press Download.")
            try:
                subprocess.run(["omarchy-notification-send", "Steam Workshop", "Wallpaper Engine license verified"], check=False)
            except OSError:
                pass
        elif code == 4:
            print("\nThis Steam account has no active Wallpaper Engine (431960) license.")
        else:
            print("\nCould not verify the Steam session. Sign in again and check Steam Guard.")
        fcntl.flock(lock, fcntl.LOCK_UN)
        input("Press Enter to close this window. ")
        return code


if __name__ == "__main__":
    try:
        sys.exit(signin(sys.argv[1]))
    except (OSError, UnicodeError, ValueError, EOFError, subprocess.SubprocessError) as error:
        print(f"Sign-in error: {error}", file=sys.stderr)
        sys.exit(1)
