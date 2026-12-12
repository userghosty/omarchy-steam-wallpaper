"""Download one Workshop item using an existing SteamCMD session."""

import fcntl
import os
import re
import signal
import subprocess
import sys
import tempfile
from pathlib import Path

from core.wallpaper import playback as backend
from core.steam import library


def run_steamcmd(command, state, env, log, timeout):
    process = subprocess.Popen(command, cwd=state, env=env, stdin=subprocess.DEVNULL,
                               stdout=log, stderr=subprocess.STDOUT, start_new_session=True)
    try:
        return process.wait(timeout=timeout)
    except subprocess.TimeoutExpired:
        try:
            os.killpg(process.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass
        process.wait()
        return None


def verify_license(steamcmd, user, state, env):
    with tempfile.TemporaryFile() as log:
        result = run_steamcmd([steamcmd, "+@ShutdownOnFailedCommand", "1", "+login", user,
                               "+licenses_for_app", "431960", "+quit"], state, env, log, 35)
        if result != 0:
            return 3
        log.seek(0)
        output = log.read()
        if b"No active license found for appID 431960." in output:
            return 4
        return 0 if re.search(rb"License packageID [0-9]+:", output) else 3


def download(config_path, item_id):
    if not library.ITEM_ID.fullmatch(item_id):
        return 1
    settings = backend.load_settings(config_path)
    state = Path(os.environ.get("XDG_STATE_HOME", Path.home() / ".local/state")) / "omarchy/kaba4ok.live-wallpaper"
    os.umask(0o077)
    state.mkdir(parents=True, exist_ok=True)
    with (state / "download.lock").open("w") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            return 8
        steamcmd = backend.find_tool(settings, "steamcmd", "steamcmd")
        if not steamcmd:
            return 5
        try:
            user = (state / "steam-user").read_text().strip()
        except FileNotFoundError:
            return 3
        if not re.fullmatch(r"[A-Za-z0-9_.-]{2,64}", user) or user.lower() == "anonymous":
            return 3
        env = {**os.environ, "LC_ALL": "C"}
        result = verify_license(steamcmd, user, state, env)
        if result:
            return result
        print("license-verified", flush=True)
        with tempfile.TemporaryFile() as log:
            base = [steamcmd, "+@ShutdownOnFailedCommand", "1", "+login", user]
            result = run_steamcmd(base + ["+workshop_download_item", "431960", item_id, "+quit"],
                                  state, env, log, 600)
            if result != 0:
                return 1
            log.seek(0)
            if f"Success. Downloaded item {item_id} to".encode() not in log.read():
                return 1
        found = library.items(library.steam_apps(settings), item_id)
        if not found:
            return 1
        item = found[0]
        if item["kind"] not in {"scene", "video"}:
            return 2
        path = Path(item["dir"]) / "scene.pkg" if item["kind"] == "scene" else Path(item["file"])
        return 0 if path.is_file() and path.stat().st_size else 1


if __name__ == "__main__":
    try:
        sys.exit(download(sys.argv[1], sys.argv[2]))
    except (OSError, UnicodeError, ValueError, subprocess.SubprocessError) as error:
        print(f"Download error: {error}", file=sys.stderr)
        sys.exit(1)
