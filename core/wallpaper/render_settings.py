"""Persistent FPS and resolution overrides keyed by library ID."""

from core.wallpaper.state import WALLPAPER_ID, read_state, save_state, state_lock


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


def save_playback(state, data):
    """Save profile and scene fields together, preserving video passthrough on reset."""
    from core.wallpaper import options

    scene = options.validate(data["options"])
    render = parse(data["fps"], data["quality"])
    before = data.get("before")
    if before is not None:
        if not isinstance(before, dict) or type(before.get("configured")) is not bool:
            raise ValueError("Invalid previous settings")
        parse(before["fps"], before["quality"])
        options.validate({k: before[k] for k in ("fullscreen", "battery")})
        render["beforeProfile"] = before
    if type(data["configured"]) is not bool or (before and not data["configured"]):
        raise ValueError("Invalid profile selection")
    with state_lock(state):
        path = state / "render-settings.json"
        scene_path = state / "scene-options.json"
        old = read_state(scene_path) if scene_path.exists() else None
        save_state(scene_path, scene)
        try:
            if data["configured"]:
                save_state(path, render)
            else:
                path.unlink(missing_ok=True)
        except OSError:
            if old is None:
                scene_path.unlink(missing_ok=True)
            else:
                save_state(scene_path, old)
            raise
