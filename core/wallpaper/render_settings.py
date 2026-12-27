"""Persistent FPS and resolution overrides keyed by library ID."""

from core.wallpaper.state import WALLPAPER_ID, read_state, save_state
from core.wallpaper.video import state_lock


def parse(fps, quality):
    if fps not in ("15", "30", "60", "120") or quality not in ("full", "half", "quarter"):
        raise ValueError("Invalid rendering settings")
    return {"fps": int(fps), "quality": quality}


def overrides(state):
    values = read_state(state / "render-overrides.json")
    if not isinstance(values, dict):
        raise ValueError("Invalid wallpaper settings")
    return values


def get(state, key):
    value = overrides(state).get(key)
    if value is None:
        return None
    if not isinstance(value, dict):
        raise ValueError("Invalid wallpaper settings")
    return parse(str(value.get("fps")), value.get("quality"))


def update(state, key, args):
    if not WALLPAPER_ID.fullmatch(key) or (args != ["reset"] and len(args) != 2):
        raise ValueError("Invalid wallpaper settings")
    with state_lock(state):
        values = overrides(state)
        if args == ["reset"]:
            values.pop(key, None)
        else:
            values[key] = parse(*args)
        save_state(state / "render-overrides.json", values)
