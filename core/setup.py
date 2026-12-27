"""First catalog launch and the user's preferred starting tab."""

import os

from core.wallpaper.state import read_state, save_state

TABS = ("personal", "catalog", "downloaded")


def setup(state, config, args):
    path = state / "setup.json"
    if args:
        if len(args) != 2 or args[0] != "finish" or args[1] not in TABS:
            raise ValueError("Invalid setup selection")
        state.mkdir(parents=True, exist_ok=True)
        save_state(path, {"tab": args[1]})
    saved = read_state(path)
    tab = saved.get("tab") if isinstance(saved, dict) else None
    if tab in TABS:
        return {"firstRun": False, "tab": tab}

    # Background watchers and locks can exist before the first catalog visit.
    existing = (config.is_file() or (state / "steam-user").is_file()
                or any(state.glob("*.json")) or any((state / "videos").glob("local-*.json"))
                or any((state / "optimized").glob("*.mp4")))
    default_tab = "downloaded" if os.getenv("LWM_PYTHON") else "catalog"
    return {"firstRun": not existing, "tab": default_tab}
