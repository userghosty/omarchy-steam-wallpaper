"""Restore a wallpaper when Omarchy finishes changing its theme."""

import fcntl
import os
from pathlib import Path

from core.desktop import legacy
from core.paths import current_background
from core.wallpaper import automation
from core.wallpaper.desktop import WallpaperMissing
from core.wallpaper.fullscreen import fullscreen_visible
from core.wallpaper.state import WALLPAPER_ID, read_state, save_state, state_lock


def current_theme():
    if not legacy():
        return "", ""
    folder = current_background().parent
    try:
        return ((folder / "theme.name").read_text().strip(),
                (folder / "theme.generation").read_text().strip())
    except FileNotFoundError:
        return "", ""


def status(state):
    name, generation = current_theme()
    data = read_state(state / "theme-bindings.json")
    bindings = data.get("bindings", {})
    return {"theme": name, "bindings": bindings,
            "pending": bool(name and generation and generation != data.get("last")
                            and name in bindings)}


def update(state, args):
    if not args:
        return status(state)
    with state_lock(state):
        data = read_state(state / "theme-bindings.json")
        bindings = data.setdefault("bindings", {})
        name, generation = current_theme()
        if not name or not generation:
            raise ValueError("Current theme unavailable")
        if len(args) == 3 and args[0] == "bind" and args[1] == name and WALLPAPER_ID.fullmatch(args[2]):
            bindings[name] = args[2]
        elif args == ["unbind", name]:
            bindings.pop(name, None)
        else:
            raise ValueError("Invalid theme binding")
        # Binding is a preference for the next theme activation.
        data["last"] = generation
        save_state(state / "theme-bindings.json", data)
    return status(state)


def theme_settled():
    runtime = Path(os.environ.get("XDG_RUNTIME_DIR", "/tmp"))
    with (runtime / "omarchy-theme-set.lock").open("a") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            return False
        return True


def tick(player):
    if not legacy():
        return 0
    with state_lock(player.state):
        if not theme_settled():
            return 0
        name, generation = current_theme()
        data = read_state(player.state / "theme-bindings.json")
        key = data.get("bindings", {}).get(name)
        if not key or not generation or data.get("last") == generation:
            return 0
        if fullscreen_visible() or read_state(player.state / "fullscreen.json"):
            return 0
        guard = automation.apply_guard(player, fullscreen_visible,
                                       theme=lambda: theme_settled() and current_theme() == (name, generation))
        try:
            item = player.item(key)
        except (RuntimeError, OSError, WallpaperMissing):
            item = {}
        if item.get("kind") in ("scene", "video"):
            if current_theme() != (name, generation):
                return 0
            code = 0 if player.active() == key else player.apply(key, guard=guard)
            if code:
                return code
        data["last"] = generation
        save_state(player.state / "theme-bindings.json", data)
        return 0
