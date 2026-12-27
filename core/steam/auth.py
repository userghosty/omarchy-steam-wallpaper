"""Interactive SteamCMD login, using the terminal for credentials."""

from core.files import lock_file, write_bytes
from core.errors import ExitCode

import fcntl
import os
import re
import subprocess
import sys
from pathlib import Path

from core.desktop import notification
from core.config import load_settings
from core.paths import find_tool, state_dir
from core.steam.downloads import verify_license


def signin(config_path):
    settings = load_settings(config_path)
    state = state_dir()
    os.umask(0o077)
    state.mkdir(parents=True, exist_ok=True)
    with lock_file(state / "download.lock") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            print("SteamCMD is unavailable or already in use.")
            return ExitCode.FAILURE
        steamcmd = find_tool(settings, "steamcmd", "steamcmd")
        if not steamcmd:
            print("SteamCMD is unavailable or already in use.")
            return ExitCode.FAILURE
        user = input("Steam account login (the account that owns Wallpaper Engine): ")
        if not re.fullmatch(r"[A-Za-z0-9_.-]{2,64}", user) or user.lower() == "anonymous":
            print("Enter your Steam account login name.")
            return ExitCode.FAILURE
        print("\nSteamCMD will ask for your password and Steam Guard if needed.\n", flush=True)
        env = {**os.environ, "LC_ALL": "C"}
        try:
            result = subprocess.run([steamcmd, "+@ShutdownOnFailedCommand", "1", "+login", user, "+quit"],
                                    cwd=state, env=env, timeout=300, pass_fds=(lock.fileno(),))
            code = verify_license(steamcmd, user, state, env, lock.fileno()) if result.returncode == 0 else ExitCode.SIGN_IN_REQUIRED
        except subprocess.TimeoutExpired:
            code = ExitCode.SIGN_IN_REQUIRED
        if code == 0:
            write_bytes(state / "steam-user", (user + "\n").encode())
            print("\nWallpaper Engine license verified. Return to the catalog and press Download.")
            try:
                subprocess.run([notification(), "Steam Workshop", "Wallpaper Engine license verified"], check=False)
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
        sys.exit(ExitCode.FAILURE)
