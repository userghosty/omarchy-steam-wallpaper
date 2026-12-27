"""Download one Workshop item using an existing SteamCMD session."""

from core.files import lock_file
from core.errors import ExitCode

import fcntl
import json
import time
import os
import re
import signal
import subprocess
import sys
import tempfile
from pathlib import Path

from core.config import ConfigError, load_settings
from core.constants import APP_ID
from core.paths import find_tool, state_dir
from core.steam import library, queue


def report(message):
    try:
        print(message, flush=True)
    except BrokenPipeError:
        # Shell reload closed the progress pipe. Still wait for SteamCMD and
        # commit the outcome instead of marking a healthy transfer as failed.
        sys.stdout = open(os.devnull, "w")


def workshop_size(item_id):
    """Return the public Workshop item size, or None when unavailable."""
    try:
        raw = subprocess.check_output([
            "curl", "--fail", "--silent", "--show-error", "--max-time", "5",
            "--proto", "=https", "--data", f"itemcount=1&publishedfileids[0]={item_id}",
            "https://api.steampowered.com/ISteamRemoteStorage/GetPublishedFileDetails/v1/",
        ], timeout=7)
        details = json.loads(raw)["response"]["publishedfiledetails"][0]
        if str(details.get("publishedfileid")) != item_id or details.get("consumer_app_id") != int(APP_ID) or details.get("result") != 1:
            return None
        size = int(details["file_size"])
        return size if 0 < size <= 100_000_000_000 else None
    except (OSError, ValueError, KeyError, IndexError, TypeError, subprocess.SubprocessError):
        return None


class DownloadProgress:
    def __init__(self, apps, item_id, total):
        self.paths = [app / "workshop/downloads" / APP_ID / item_id for app in apps]
        self.total = total
        self.previous = None
        self.last = None
        self.growing = False

    def sample(self):
        directories = [p for p in self.paths if p.is_dir() and not p.is_symlink()]
        if not self.total or len(directories) != 1:
            return self.clear()
        size = 0
        try:
            for root, dirs, files in os.walk(directories[0], followlinks=False):
                dirs[:] = [d for d in dirs if not (Path(root) / d).is_symlink()]
                for name in files:
                    file = Path(root) / name
                    if not file.is_symlink():
                        size += file.stat().st_size
        except OSError:
            return self.clear()
        if not 0 < size < self.total or (self.previous is not None and size < self.previous):
            return self.clear()
        if self.previous is not None and size > self.previous:
            self.growing = True
        self.previous = size
        if self.growing:
            percent = min(99, size * 100 // self.total)
            if percent != self.last:
                self.last = percent
                report(f"progress:{percent}")

    def clear(self):
        if self.last is not None:
            report("progress:unknown")
        self.previous = self.last = None
        self.growing = False


def run_steamcmd(command, state, env, log, timeout, progress=None, lock_fd=None):
    # SteamCMD has its own session. Closing the CLI must not leave it writing
    # to the library after the download lock has been released.
    cancelled = False

    def cancel(signum, frame):
        nonlocal cancelled
        cancelled = True

    previous = signal.signal(signal.SIGTERM, cancel)
    try:
        process = subprocess.Popen(command, cwd=state, env=env, stdin=subprocess.DEVNULL,
                                   stdout=log, stderr=subprocess.STDOUT, start_new_session=True,
                                   pass_fds=() if lock_fd is None else (lock_fd,))
        completed = False
        try:
            deadline = time.monotonic() + timeout
            while not cancelled:
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    break
                try:
                    result = process.wait(timeout=min(1, remaining))
                    completed = True
                    if cancelled:
                        break
                    return result
                except subprocess.TimeoutExpired:
                    if remaining <= 1 or cancelled:
                        break
                    if progress is not None:
                        progress.sample()
        finally:
            if not completed:
                try:
                    os.killpg(process.pid, signal.SIGKILL)
                except ProcessLookupError:
                    pass
                process.wait()
        if cancelled:
            raise SystemExit(128 + signal.SIGTERM)
        return None
    finally:
        signal.signal(signal.SIGTERM, previous)


def verify_license(steamcmd, user, state, env, lock_fd=None):
    with tempfile.TemporaryFile() as log:
        result = run_steamcmd([steamcmd, "+@ShutdownOnFailedCommand", "1", "+login", user,
                               "+licenses_for_app", APP_ID, "+quit"], state, env, log, 35, lock_fd=lock_fd)
        if result != 0:
            return ExitCode.SIGN_IN_REQUIRED
        log.seek(0)
        output = log.read()
        if f"No active license found for appID {APP_ID}.".encode() in output:
            return ExitCode.NO_LICENSE
        return ExitCode.SUCCESS if re.search(rb"License packageID [0-9]+:", output) else ExitCode.SIGN_IN_REQUIRED


def installed(apps, item_id):
    found = library.items(apps, item_id)
    if not found:
        return ExitCode.FAILURE
    item = found[0]
    if item["kind"] not in {"scene", "video"}:
        return ExitCode.UNSUPPORTED
    path = Path(item["dir"]) / "scene.pkg" if item["kind"] == "scene" else Path(item["file"])
    return ExitCode.SUCCESS if path.is_file() and path.stat().st_size else ExitCode.FAILURE


def download(config_path, item_id, *, queued=False):
    if not library.ITEM_ID.fullmatch(item_id):
        return ExitCode.FAILURE
    state = state_dir()
    os.umask(0o077)
    state.mkdir(parents=True, exist_ok=True)
    with lock_file(state / "download.lock") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            return ExitCode.BUSY
        if queued and not queue.ready(state, item_id):
            return ExitCode.BUSY
        code = ExitCode.FAILURE
        try:
            settings = load_settings(config_path)
            if queued:
                apps = library.steam_apps(settings)
                # Steam may already have populated content while a staged
                # download remains. Resume through SteamCMD in that case.
                if not any((app / "workshop/downloads" / APP_ID / item_id).exists() for app in apps):
                    code = installed(apps, item_id)
                    if code != ExitCode.FAILURE:
                        return code
            code = transfer(settings, state, item_id, lock.fileno())
            return code
        except ConfigError:
            code = ExitCode.INVALID_CONFIG
            raise
        finally:
            if queued:
                queue.finish(state, item_id, code)


def transfer(settings, state, item_id, lock_fd):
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
    result = verify_license(steamcmd, user, state, env, lock_fd)
    if result:
        return result
    report("license-verified")
    progress = DownloadProgress(library.steam_apps(settings), item_id, workshop_size(item_id))
    with tempfile.TemporaryFile() as log:
        base = [steamcmd, "+@ShutdownOnFailedCommand", "1", "+login", user]
        result = run_steamcmd(base + ["+workshop_download_item", APP_ID, item_id, "+quit"],
                              state, env, log, 600, progress, lock_fd)
        if result != 0:
            return ExitCode.FAILURE
        log.seek(0)
        if f"Success. Downloaded item {item_id} to".encode() not in log.read():
            return ExitCode.FAILURE
    return installed(library.steam_apps(settings), item_id)


if __name__ == "__main__":
    try:
        sys.exit(download(sys.argv[1], sys.argv[2]))
    except (OSError, UnicodeError, ValueError, subprocess.SubprocessError) as error:
        print(f"Download error: {error}", file=sys.stderr)
        sys.exit(ExitCode.FAILURE)
