"""Find installed Wallpaper Engine projects in local Steam libraries."""

from core.errors import ExitCode

import json
import os
import re
import sys
from pathlib import Path
from core.config import ConfigError, load_settings
from core.constants import APP_ID
from core.paths import portable_tool, state_dir

ITEM_ID = re.compile(r"[0-9]{1,20}")
LIBRARY_PATH = re.compile(r'^\s*"path"\s+"((?:[^"\\]|\\.)*)"\s*$', re.MULTILINE)
VIDEO_EXTENSIONS = {".mp4", ".mkv", ".webm", ".mov", ".m4v"}
IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".png", ".webp", ".gif"}


def steam_apps(settings, *, shared_only=False):
    home = Path.home()
    data = Path(os.environ.get("XDG_DATA_HOME", home / ".local/share"))
    roots = [
        data / "Steam", home / ".steam/steam", home / ".steam/root",
        home / ".var/app/com.valvesoftware.Steam/.local/share/Steam",
        home / "snap/steam/common/.local/share/Steam", home / "Steam",
    ]
    if not shared_only:
        roots.extend((state_dir(), portable_tool("steamcmd").parent))
    extra = settings.get("steam_roots", [])
    if isinstance(extra, list):
        roots.extend(Path(root) for root in extra if isinstance(root, str))
    steamcmd = settings.get("steamcmd")
    if not shared_only and isinstance(steamcmd, str):
        try:
            steamcmd_path = Path(steamcmd).expanduser()
            if steamcmd_path.is_absolute():
                roots.append(steamcmd_path.parent)
        except (OSError, RuntimeError, ValueError):
            pass
    apps = {}
    for root in roots:
        try:
            appdir = (root.expanduser() / "steamapps").resolve()
            if appdir in apps or not appdir.is_dir():
                continue
        except (OSError, RuntimeError, ValueError):
            continue
        apps[appdir] = None
        try:
            with (appdir / "libraryfolders.vdf").open(encoding="utf-8") as file:
                raw = file.read(512_000)
        except (OSError, UnicodeError):
            continue
        for match in LIBRARY_PATH.finditer(raw):
            value = re.sub(r'\\(["\\])', r"\1", match[1])
            path = Path(value)
            if path.is_absolute():
                try:
                    folder = (path / "steamapps").resolve()
                    if folder.is_dir():
                        apps[folder] = None
                except (OSError, RuntimeError, ValueError):
                    continue
    return apps.keys()


def project_file(directory, name, suffixes):
    if not isinstance(name, str) or not name or "\n" in name:
        return None
    relative = Path(name)
    if relative.is_absolute() or ".." in relative.parts:
        return None
    path = directory / relative
    if path.suffix.lower() not in suffixes or not path.is_file():
        return None
    resolved = path.resolve()
    return str(resolved) if resolved.is_relative_to(directory) else None


def read_item(directory):
    if directory.is_symlink() or not directory.is_dir():
        return None
    descriptor = directory / "project.json"
    if descriptor.is_symlink():
        return None
    try:
        with descriptor.open(encoding="utf-8-sig") as file:
            item = json.loads(file.read(262_144))
    except (OSError, ValueError):
        return None
    if not isinstance(item, dict):
        return None
    kind = str(item.get("type", "")).lower()
    file = project_file(directory, item.get("file"), VIDEO_EXTENSIONS)
    package = project_file(directory, "scene.pkg", {".pkg"})
    if (kind == "video" and not file) or (kind == "scene" and not package):
        # Steam may have created the directory before the download finished.
        return None
    return {
        "workshopId": directory.name,
        "title": str(item.get("title") or directory.name)[:180],
        "kind": kind,
        "dir": str(directory),
        "file": file,
        "thumb": project_file(directory, item.get("preview"), IMAGE_EXTENSIONS),
    }


def items(apps, item_id=None):
    found = {}
    for appdir in apps:
        root = appdir / "workshop/content" / APP_ID
        try:
            candidates = [root / item_id] if item_id else sorted(root.glob("*"))
        except (OSError, RuntimeError):
            # An unreadable library must not hide items from other libraries.
            continue
        for directory in candidates:
            if ITEM_ID.fullmatch(directory.name) and directory.name not in found:
                try:
                    item = read_item(directory)
                except (OSError, RuntimeError):
                    # Skip only the damaged item; keep reading the remainder.
                    continue
                if item:
                    found[directory.name] = item
    return sorted(found.values(), key=lambda item: item["title"].casefold())


def main(argv=None):
    args = sys.argv[1:] if argv is None else argv
    try:
        settings = load_settings(args[0])
    except ConfigError as error:
        print(str(error), file=sys.stderr)
        sys.exit(ExitCode.INVALID_CONFIG)
    apps = steam_apps(settings)
    action = args[1]
    if action == "assets":
        for appdir in apps:
            candidate = appdir / "common/wallpaper_engine/assets"
            if candidate.is_dir():
                print(candidate)
                return
        sys.exit(ExitCode.FAILURE)
    if action == "find":
        item_id = args[2]
        if not ITEM_ID.fullmatch(item_id):
            sys.exit(ExitCode.FAILURE)
        result = items(apps, item_id)
        if not result:
            sys.exit(ExitCode.FAILURE)
        print(json.dumps(result[0], ensure_ascii=False))
        return
    print(json.dumps(items(apps), ensure_ascii=False))


if __name__ == "__main__":
    main()
