"""Download one Workshop item using an existing SteamCMD session."""

from core.errors import ExitCode

import fcntl
import os
import re
import signal
import subprocess
import sys
import tempfile
from pathlib import Path

from core.config import load_settings
from core.constants import APP_ID
from core.paths import find_tool, state_dir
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
                               "+licenses_for_app", APP_ID, "+quit"], state, env, log, 35)
        if result != 0:
            return ExitCode.SIGN_IN_REQUIRED
        log.seek(0)
        output = log.read()
        if f"No active license found for appID {APP_ID}.".encode() in output:
            return ExitCode.NO_LICENSE
        return ExitCode.SUCCESS if re.search(rb"License packageID [0-9]+:", output) else ExitCode.SIGN_IN_REQUIRED


def download(config_path, item_id):
    if not library.ITEM_ID.fullmatch(item_id):
        return ExitCode.FAILURE
    settings = load_settings(config_path)
    state = state_dir()
    os.umask(0o077)
    state.mkdir(parents=True, exist_ok=True)
    with (state / "download.lock").open("w") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            return ExitCode.BUSY
        steamcmd = find_tool(settings, "steamcmd", "steamcmd")
        if not steamcmd:
            return ExitCode.STEAMCMD_MISSING
        try:
            user = (state / "steam-user").read_text().strip()
        except FileNotFoundError:
            return ExitCode.SIGN_IN_REQUIRED
        if not re.fullmatch(r"[A-Za-z0-9_.-]{2,64}", user) or user.lower() == "anonymous":
            return ExitCode.SIGN_IN_REQUIRED
        env = {**os.environ, "LC_ALL": "C"}
        result = verify_license(steamcmd, user, state, env)
        if result:
            return result
        print("license-verified", flush=True)
        with tempfile.TemporaryFile() as log:
            base = [steamcmd, "+@ShutdownOnFailedCommand", "1", "+login", user]
            result = run_steamcmd(base + ["+workshop_download_item", APP_ID, item_id, "+quit"],
                                  state, env, log, 600)
            if result != 0:
                return ExitCode.FAILURE
            log.seek(0)
            if f"Success. Downloaded item {item_id} to".encode() not in log.read():
                return ExitCode.FAILURE
        found = library.items(library.steam_apps(settings), item_id)
        if not found:
            return ExitCode.FAILURE
        item = found[0]
        if item["kind"] not in {"scene", "video"}:
            return ExitCode.UNSUPPORTED
        path = Path(item["dir"]) / "scene.pkg" if item["kind"] == "scene" else Path(item["file"])
        return ExitCode.SUCCESS if path.is_file() and path.stat().st_size else ExitCode.FAILURE


if __name__ == "__main__":
    try:
        sys.exit(download(sys.argv[1], sys.argv[2]))
    except (OSError, UnicodeError, ValueError, subprocess.SubprocessError) as error:
        print(f"Download error: {error}", file=sys.stderr)
        sys.exit(ExitCode.FAILURE)
