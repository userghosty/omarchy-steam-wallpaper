"""Daily wallpaper changes, with one successful application per time slot."""
from datetime import datetime, timedelta
import re

from core.wallpaper import automation, collections
from core.wallpaper.desktop import WallpaperMissing
from core.wallpaper.fullscreen import fullscreen_visible
from core.wallpaper.state import WALLPAPER_ID, read_state, save_state, state_lock


def settings(state, args):
    path = state / "schedule.json"
    if not args:
        return read_state(path)
    with state_lock(state):
        data = read_state(path)
        entries = data.setdefault("entries", {})
        if args == ["off"]:
            data["enabled"] = False
        elif args == ["on"]:
            data["enabled"] = True
            data.pop("last", None)
        elif len(args) == 2 and args[0] == "remove":
            entries.pop(args[1], None)
        elif len(args) == 4 and args[0] == "set":
            _, time, kind, target = args
            if not re.fullmatch(r"(?:[01][0-9]|2[0-3]):[0-5][0-9]", time):
                raise ValueError("Invalid schedule time")
            if kind == "wallpaper" and WALLPAPER_ID.fullmatch(target):
                pass
            elif kind == "collection" and any(g["name"] == target and g["ids"]
                                                 for g in collections.update(state, [])):
                pass
            else:
                raise ValueError("Invalid schedule target")
            entries[time] = {"kind": kind, "target": target}
            data.pop("last", None)
        else:
            raise ValueError("Invalid schedule action")
        save_state(path, data)
        return data


def slot(entries, now):
    times = sorted(entries)
    if not times:
        return None
    eligible = [time for time in times if time <= now.strftime("%H:%M")]
    time = eligible[-1] if eligible else times[-1]
    day = now.date() if eligible else (now - timedelta(days=1)).date()
    return str(day) + "T" + time, entries[time]


def tick(player, now=None):
    with state_lock(player.state):
        data = settings(player.state, [])
        if not data.get("enabled") or automation.layout_active(player) or automation.theme_pending(player.state):
            return 0
        selected = slot(data.get("entries", {}), now or datetime.now())
        if not selected or selected[0] == data.get("last"):
            return 0
        if fullscreen_visible() or read_state(player.state / "fullscreen.json"):
            return 0
        guard = automation.apply_guard(player, fullscreen_visible)
        stamp, entry = selected
        keys = [entry["target"]]
        if entry["kind"] == "collection":
            keys = next((g["ids"] for g in collections.update(player.state, [])
                         if g["name"] == entry["target"]), [])
        for key in keys:
            try:
                item = player.item(key)
            except (RuntimeError, OSError, WallpaperMissing):
                continue
            if item["kind"] not in ("scene", "video"):
                continue
            code = 0 if player.active() == key else player.apply(key, guard=guard)
            if code:
                return code
            break
        data["last"] = stamp
        save_state(player.state / "schedule.json", data)
        return 0
