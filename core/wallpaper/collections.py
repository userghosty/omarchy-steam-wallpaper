"""Store named wallpaper collections independently of the media files."""

import fcntl

from core.files import lock_file
from core.wallpaper.state import WALLPAPER_ID, read_state, save_state


def valid_name(name):
    return (isinstance(name, str) and 0 < len(name) <= 48
            and name == name.strip() and name.isprintable())


def update(state, args):
    state.mkdir(parents=True, exist_ok=True)
    path = state / "collections.json"
    with lock_file(state / "collections.lock") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        groups = read_state(path)
        if not isinstance(groups, dict) or not all(
            valid_name(name) and isinstance(ids, list)
            and all(isinstance(key, str) and WALLPAPER_ID.fullmatch(key) for key in ids)
            for name, ids in groups.items()
        ):
            raise ValueError("Invalid collection data")
        if args:
            change(groups, args)
            save_state(path, groups)
        return [{"name": name, "ids": ids} for name, ids in groups.items()]


def change(groups, args):
    action = args[0]
    if action == "discard" and len(args) == 2 and WALLPAPER_ID.fullmatch(args[1]):
        for ids in groups.values():
            if args[1] in ids:
                ids.remove(args[1])
        return
    if len(args) not in (2, 3) or not valid_name(args[1]):
        raise ValueError("Invalid collection name")
    name = args[1]
    if action == "create":
        if any(existing.casefold() == name.casefold() for existing in groups):
            raise ValueError("Collection already exists")
        groups[name] = []
        if len(args) == 2:
            return
        action = "add"
    if name not in groups:
        raise ValueError("Unknown collection")
    if action == "delete" and len(args) == 2:
        del groups[name]
        return
    if action not in {"add", "remove"} or len(args) != 3 or not WALLPAPER_ID.fullmatch(args[2]):
        raise ValueError("Invalid collection action")
    key = args[2]
    ids = groups[name]
    if action == "add" and key not in ids:
        ids.append(key)
    elif action == "remove" and key in ids:
        ids.remove(key)
