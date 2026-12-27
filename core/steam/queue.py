"""Durable Workshop FIFO. Queue edits never wait for the SteamCMD session."""

import fcntl
from contextlib import contextmanager

from core.errors import ExitCode
from core.files import lock_file
from core.steam.library import ITEM_ID
from core.wallpaper.state import read_state, save_state


def job(item_id, title):
    if not isinstance(item_id, str) or not ITEM_ID.fullmatch(item_id):
        raise ValueError("Invalid Workshop ID")
    title = title[:180].strip() if isinstance(title, str) else ""
    return {"itemId": item_id, "title": title if title.isprintable() and title else item_id}


def load(path):
    try:
        data = read_state(path)
    except (ValueError, RecursionError):
        data = {}
    if not isinstance(data, dict) or not isinstance(data.get("jobs"), list):
        data = {}
    jobs = {}
    for row in data.get("jobs", []):
        if not isinstance(row, dict):
            continue
        try:
            entry = job(row.get("itemId"), row.get("title"))
        except ValueError:
            continue
        jobs.setdefault(entry["itemId"], entry)
    paused = bool(jobs) and data.get("paused") is True
    error = data.get("error")
    if type(error) is not int or error not in (1, 3, 4, 5, 9):
        error = 1
    return {"jobs": list(jobs.values()), "paused": paused, "error": error if paused else 0}


@contextmanager
def transaction(state):
    state.mkdir(parents=True, exist_ok=True)
    path = state / "download-queue.json"
    with lock_file(state / "download-queue.lock") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        data = load(path)
        yield data
        save_state(path, data)


def update(state, args):
    if not args:
        return load(state / "download-queue.json")
    with transaction(state) as data:
        jobs = data["jobs"]
        head = jobs[0]["itemId"] if jobs else None
        action, *values = args
        if action == "enqueue" and len(values) == 2:
            entry = job(*values)
            if not any(row["itemId"] == entry["itemId"] for row in jobs):
                jobs.append(entry)
        elif action in ("clear", "remove", "retry") and len(values) == 1:
            key = values[0]
            if action == "clear" and head == key:
                del jobs[1:]
            elif action == "remove" and (key != head or data["paused"]):
                jobs[:] = [row for row in jobs if row["itemId"] != key]
            if key == head and action in ("remove", "retry"):
                data.update(paused=False, error=0)
        else:
            raise ValueError("Invalid download queue action")
    return data


def ready(state, key):
    data = update(state, [])
    return bool(data["jobs"]) and not data["paused"] and data["jobs"][0]["itemId"] == key


def finish(state, key, code):
    # Called by the downloader while it still owns download.lock, even if the
    # widget that requested the download has gone away.
    with transaction(state) as data:
        jobs = data["jobs"]
        if jobs and jobs[0]["itemId"] == key:
            if code in (ExitCode.SUCCESS, ExitCode.UNSUPPORTED):
                jobs.pop(0)
                data.update(paused=False, error=0)
            else:
                data.update(paused=True, error=int(code))
