"""Saved per-output Workshop wallpaper assignments."""

import re
from core.wallpaper.state import read_state, save_state, state_lock

MONITOR = re.compile(r"[A-Za-z0-9_.:-]{1,128}")
WORKSHOP = re.compile(r"[0-9]{1,20}")


def validate(value):
    if (not isinstance(value, dict) or len(value) > 32
            or any(not MONITOR.fullmatch(name) or not isinstance(key, str)
                   or not WORKSHOP.fullmatch(key) for name, key in value.items())):
        raise ValueError("Invalid monitor layout")
    return value


def settings(player):
    return {"monitors": player.desktop.monitor_names(),
            "layout": validate(read_state(player.state / "monitor-layout.json"))}


def resolve(player, layout):
    paths = {}
    for name, key in validate(layout).items():
        item = player.item(key)
        if item["kind"] not in ("scene", "video") or not item.get("dir"):
            raise ValueError("Unsupported monitor wallpaper")
        paths[name] = item["dir"]
    return paths


def apply(player, layout):
    with state_lock(player.state):
        validate(layout)
        connected = player.desktop.monitor_names()
        if not connected or not any(name in layout for name in connected):
            raise ValueError("Select a wallpaper for a connected monitor")
        resolve(player, layout)
        anchor = next(layout[name] for name in connected if name in layout)
        code = player.apply(anchor, layout=layout)
        if not code:
            save_state(player.state / "monitor-layout.json", layout)
        return code
