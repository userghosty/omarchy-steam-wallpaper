"""Python helpers for the wallpaper widget's gradual migration."""

import json
import os
import shutil
import sys
from pathlib import Path


def load_settings(path):
    try:
        with Path(path).open(encoding="utf-8") as file:
            settings = json.loads(file.read(64_000))
    except FileNotFoundError:
        return {}
    if not isinstance(settings, dict):
        raise ValueError("Configuration must be a JSON object")
    return settings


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


def main():
    action = sys.argv[1]
    if action == "dependencies":
        for program in ("python", "jq", "curl", "inotifywait"):
            if not shutil.which(program):
                print(program)
        return 0
    if action == "find-tool":
        path = find_tool(load_settings(sys.argv[2]), sys.argv[3], sys.argv[4])
        if not path:
            return 1
        print(path)
        return 0
    return 2


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (OSError, UnicodeError, ValueError) as error:
        print(f"Configuration error: {error}", file=sys.stderr)
        sys.exit(1)
