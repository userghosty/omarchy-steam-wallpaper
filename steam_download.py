"""Download one Workshop item using an existing SteamCMD session."""

import fcntl
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path

import backend
import library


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
        with tempfile.TemporaryFile() as log:
            base = [steamcmd, "+@ShutdownOnFailedCommand", "1", "+login", user]
            try:
                result = subprocess.run(base + ["+licenses_for_app", "431960", "+quit"],
                                        cwd=state, env=env, stdin=subprocess.DEVNULL,
                                        stdout=log, stderr=subprocess.STDOUT, timeout=35)
            except subprocess.TimeoutExpired:
                return 3
            if result.returncode:
                return 3
            log.seek(0)
            license_output = log.read()
            if b"No active license found for appID 431960." in license_output:
                return 4
            if not re.search(rb"License packageID [0-9]+:", license_output):
                return 3
            print("license-verified", flush=True)
            log.seek(0)
            log.truncate()
            try:
                result = subprocess.run(base + ["+workshop_download_item", "431960", item_id, "+quit"],
                                        cwd=state, env=env, stdin=subprocess.DEVNULL,
                                        stdout=log, stderr=subprocess.STDOUT, timeout=600)
            except subprocess.TimeoutExpired:
                return 1
            if result.returncode:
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
