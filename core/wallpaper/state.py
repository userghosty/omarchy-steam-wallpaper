"""Read and atomically update wallpaper playback state."""

import json
import os
import re
import tempfile

WALLPAPER_ID = re.compile(r"(?:[0-9]{1,20}|local-[a-f0-9]{64})")


def read_favorites(path):
    try:
        favorites = json.loads(path.read_text())
    except FileNotFoundError:
        favorites = []
    if not isinstance(favorites, list) or not all(
        isinstance(item, str) and WALLPAPER_ID.fullmatch(item) for item in favorites
    ):
        raise ValueError("Invalid favorites")
    return favorites


def read_state(path):
    try:
        return json.loads(path.read_text())
    except FileNotFoundError:
        return {}


def save_state(path, state):
    fd, pending = tempfile.mkstemp(prefix="playback.", dir=path.parent)
    try:
        with os.fdopen(fd, "w") as file:
            json.dump(state, file)
        os.replace(pending, path)
    finally:
        if os.path.exists(pending):
            os.unlink(pending)


def read_fullscreen(path):
    saved = read_state(path)
    if not isinstance(saved, dict) or (saved and (
        saved.get("mode") not in ("pause", "game", "continue")
        or not isinstance(saved.get("poster"), str)
        or not isinstance(saved.get("playback"), dict)
    )):
        raise ValueError("Invalid fullscreen state")
    return saved


def same_selection(saved, current):
    """History can change while a wallpaper is parked for fullscreen."""
    if not saved:
        return False
    return {k: v for k, v in saved.items() if k != "history"} == {
        k: v for k, v in current.items() if k != "history"
    }
