"""Validated optional scene renderer settings."""

from core.wallpaper.state import read_state, save_state

DEFAULTS = {"fullscreen": "pause", "battery": "continue", "post": "default",
            "shadows": "default", "volumetrics": "default", "msaa": "default"}
CHOICES = {"fullscreen": {"pause", "continue", "game"}, "battery": {"pause", "continue"},
           "post": {"default", "disabled", "enabled", "ultra"},
           "shadows": {"default", "disabled", "low", "medium", "high", "ultra"},
           "volumetrics": {"default", "disabled", "low", "medium", "high", "ultra"},
           "msaa": {"default", "none", "x2", "x4", "x8"}}


def validate(value):
    if not isinstance(value, dict) or set(value) - set(DEFAULTS):
        raise ValueError("Invalid scene options")
    result = DEFAULTS | value
    if any(not isinstance(result[key], str) or result[key] not in choices for key, choices in CHOICES.items()):
        raise ValueError("Invalid scene options")
    return result


def load(path):
    return validate(read_state(path))


def save(path, value):
    result = validate(value)
    path.parent.mkdir(parents=True, exist_ok=True)
    save_state(path, result)
    return result


def arguments(options):
    options = validate(options)
    args = []
    if options["fullscreen"] == "continue":
        args.append("--no-fullscreen-pause")
    if options["battery"] == "pause":
        args.append("--pause-on-battery")
    for key, flag in (("post", "--post-processing"), ("shadows", "--shadows"),
                      ("volumetrics", "--volumetrics"), ("msaa", "--msaa")):
        if options[key] != "default":
            args.extend([flag, options[key]])
    return args
