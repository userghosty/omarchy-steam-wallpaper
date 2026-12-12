"""Shared paths and executable discovery for the plugin."""

import os
import shutil
from pathlib import Path


def config_file():
    return Path(os.environ.get("XDG_CONFIG_HOME", Path.home() / ".config")) / "omarchy/steam-wallpaper.json"


def state_dir():
    return Path(os.environ.get("XDG_STATE_HOME", Path.home() / ".local/state")) / "omarchy/kaba4ok.live-wallpaper"


def current_background():
    return Path.home() / ".local/state/omarchy/current/background"


def find_tool(settings, key, executable):
    configured = settings.get(key) or ""
    if not isinstance(configured, str):
        raise ValueError(f"Invalid {key} path")
    if configured:
        path = Path(configured)
        return str(path) if path.is_absolute() and path.is_file() and os.access(path, os.X_OK) else None
    found = shutil.which(executable)
    if found:
        return found
    if key == "renderer":
        path = Path.home() / ".local/opt/steam-workshop-renderer/linux-wallpaperengine"
        if path.is_file() and os.access(path, os.X_OK):
            return str(path)
    return None
