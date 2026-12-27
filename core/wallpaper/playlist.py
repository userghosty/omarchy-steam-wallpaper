"""Rotate a collection without interrupting fullscreen or manual backgrounds."""
import random
import time

from core.wallpaper import automation, collections
from core.wallpaper.desktop import WallpaperMissing
from core.wallpaper.fullscreen import fullscreen_visible
from core.wallpaper.state import read_state, save_state, state_lock


def settings(state, args):
    path = state / "playlist.json"
    if not args:
        return read_state(path)
    with state_lock(state):
        if args == ["off"]:
            data = {}
        else:
            name, mode, minutes = args
            minutes = int(minutes)
            if mode not in ("ordered", "random") or minutes not in (1, 5, 15, 30, 60):
                raise ValueError("Invalid playlist settings")
            if not any(g["name"] == name and g["ids"] for g in collections.update(state, [])):
                raise ValueError("Empty or missing collection")
            data = dict(name=name, mode=mode, minutes=minutes, start=True)
        save_state(path, data)
        return data


def tick(player):
    with state_lock(player.state):
        data = settings(player.state, [])
        if (not data or read_state(player.state / "schedule.json").get("enabled")
                or automation.layout_active(player) or automation.theme_pending(player.state)):
            return 0
        # A second controller may fire just after the first released the lock.
        now = time.time()
        elapsed = now - data.get("lastRotation", 0)
        if "lastRotation" in data and 0 <= elapsed < data["minutes"] * 60:
            return 0
        if fullscreen_visible() or read_state(player.state / "fullscreen.json"):
            return 0
        guard = automation.apply_guard(player, fullscreen_visible)
        active = player.active()
        if not active and not data.get("start"):
            return 0
        groups = collections.update(player.state, [])
        ids = next((g["ids"] for g in groups if g["name"] == data["name"]), [])
        if active in ids:
            index = ids.index(active) + 1
            ids = ids[index:] + ids[:index]
        candidates = [key for key in ids if key != active]
        if data["mode"] == "random":
            random.shuffle(candidates)
        for key in candidates:
            try:
                item = player.item(key)
            except (RuntimeError, OSError, WallpaperMissing):
                continue
            if item["kind"] in ("scene", "video"):
                code = player.apply(key, guard=guard)
                if code:
                    return code
                data.update(start=False, lastRotation=now)
                save_state(player.state / "playlist.json", data)
                return 0
        if active in ids and data.get("start"):
            data["start"] = False
            save_state(player.state / "playlist.json", data)
        return 0
