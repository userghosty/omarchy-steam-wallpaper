"""Manage cache capacity and protect playback, restore and imported videos."""

import re
from pathlib import Path

from core.paths import current_background
from core.wallpaper.state import read_state, save_state, state_lock

CACHE_LIMITS_MIB = (0, 512, 1024, 2048, 5120, 10240)


def cache_dir(state):
    path = Path(state) / "video-cache"
    if path.is_symlink():
        raise ValueError("Refusing a linked video cache")
    return path


def cache_files(state):
    cache = cache_dir(state)
    if not cache.is_dir():
        return []
    return sorted(path for path in cache.iterdir() if not path.is_symlink() and path.is_file())


def resolved_path(path):
    try:
        return path.resolve()
    except (OSError, RuntimeError):
        return path


def active_cache_files(state, files=None):
    files = files if files is not None else cache_files(state)
    candidates = set()
    background = current_background()
    if background.exists():
        candidates.add(resolved_path(background))
    playback = Path(state) / "playback.json"
    if playback.is_file():
        try:
            data = read_state(playback)
        except ValueError:
            data = {}
        if isinstance(data, dict):
            for key in ("target", "restore"):
                target = data.get(key)
                if isinstance(target, str) and target:
                    try:
                        candidates.add(Path(target).resolve(strict=True))
                    except (OSError, RuntimeError):
                        pass
    if not candidates:
        return set()
    return {path for path in files if resolved_path(path) in candidates}


def protected_cache_files(state, files=None):
    protected = active_cache_files(state, files)
    # A user may import a generated copy as a personal wallpaper.
    for reference in (Path(state) / "videos").glob("local-*.json"):
        item = read_state(reference)
        if isinstance(item, dict) and isinstance(item.get("file"), str):
            protected.add(Path(item["file"]))
    return protected


def cache_limit(state):
    data = read_state(Path(state) / "cache-limit.json")
    limit = data.get("limitMiB", 0) if isinstance(data, dict) else None
    if type(limit) is not int or limit not in CACHE_LIMITS_MIB:
        raise ValueError("Invalid cache limit")
    return limit


def enforce_cache_limit(state):
    """Run while holding the playback lock, after the new target has been saved."""
    limit = cache_limit(state) * 1024 * 1024
    if not limit:
        return
    files = cache_files(state)
    sizes = {path: path.stat() for path in files}
    excess = sum(stat.st_size for stat in sizes.values()) - limit
    if excess <= 0:
        return
    protected = protected_cache_files(state, files)
    for path in sorted(files, key=lambda item: sizes[item].st_mtime_ns):
        if path in protected or path.is_symlink() or not re.fullmatch(r"[a-f0-9]{64}\.(?:mp4|mkv)", path.name):
            continue
        path.unlink()
        excess -= sizes[path].st_size
        if excess <= 0:
            break


def set_cache_limit(state, value):
    if value not in {str(limit) for limit in CACHE_LIMITS_MIB}:
        raise ValueError("Invalid cache limit")
    with state_lock(state):
        save_state(Path(state) / "cache-limit.json", {"limitMiB": int(value)})
        enforce_cache_limit(state)
        return cache_info(state)


def cache_info(state):
    sizes = {}
    for path in cache_files(state):
        try:
            sizes[path] = path.stat().st_size
        except FileNotFoundError:
            pass
    active = [path for path in active_cache_files(state, list(sizes)) if path in sizes]
    return {
        "limitMiB": cache_limit(state),
        "bytes": sum(sizes.values()),
        "files": len(sizes),
        "activeBytes": sum(sizes[path] for path in active),
        "activeFiles": len(active),
        "active": str(active[0]) if active else "",
    }


def clean_cache(state):
    with state_lock(state):
        protected = protected_cache_files(state)
        freed_bytes = 0
        freed_files = 0
        for path in cache_files(state):
            if path in protected or path.suffix.lower() not in {".mp4", ".mkv"}:
                continue
            try:
                size = path.stat().st_size
                path.unlink()
            except FileNotFoundError:
                continue
            freed_bytes += size
            freed_files += 1
        info = cache_info(state)
    info["freedBytes"] = freed_bytes
    info["freedFiles"] = freed_files
    return info
