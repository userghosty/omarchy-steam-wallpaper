"""Manage references to user-owned videos without copying the originals."""

import fcntl
import hashlib
import re
import subprocess
from pathlib import Path
from urllib.parse import unquote, urlsplit

from core.paths import current_background
from core.wallpaper import collections
from core.wallpaper.state import read_favorites, read_state, save_state
from core.wallpaper.video import state_lock

LOCAL_ID = re.compile(r"local-[a-f0-9]{64}")


def import_video(state, value):
    if value.startswith("file:"):
        url = urlsplit(value)
        if url.netloc not in ("", "localhost"):
            raise ValueError("Expected a local file")
        value = unquote(url.path)
    source = Path(value).resolve(strict=True)
    if not source.is_file() or source.suffix.lower() not in {".mp4", ".webm", ".mkv"}:
        raise ValueError("Unsupported video")
    key = "local-" + hashlib.sha256(bytes(source)).hexdigest()
    folder = state / "videos"
    folder.mkdir(parents=True, exist_ok=True)
    result = subprocess.run([
        "ffmpeg", "-nostdin", "-v", "error", "-protocol_whitelist", "file",
        "-format_whitelist", "mov,matroska,webm", "-i", str(source), "-map", "0:V:0",
        "-frames:v", "1", "-vf", "scale=480:270:force_original_aspect_ratio=decrease",
        "-f", "image2pipe", "-vcodec", "mjpeg", "pipe:1"
    ], capture_output=True, check=True, timeout=30)
    if not result.stdout:
        raise ValueError("No video frame")
    with state_lock(state):
        (folder / (key + ".jpg")).write_bytes(result.stdout)
        save_state(folder / (key + ".json"), {"file": str(source)})
    return key


def items(state, key=None):
    folder = state / "videos"
    if key is not None and not LOCAL_ID.fullmatch(key):
        raise ValueError("Invalid local ID")
    paths = [folder / (key + ".json")] if key else folder.glob("local-*.json")
    rows = []
    for path in paths:
        if not LOCAL_ID.fullmatch(path.stem):
            continue
        try:
            source = Path(read_state(path)["file"])
            available = source.is_file()
        except (ValueError, KeyError, TypeError, OSError):
            continue
        if key and not available:
            continue
        rows.append({"workshopId": path.stem, "personal": True, "kind": "video",
                     "title": source.stem, "file": str(source), "missing": not available,
                     "thumb": str(path.with_suffix(".jpg"))})
    return sorted(rows, key=lambda row: row["title"].casefold())


def remove_video(state, key):
    if not LOCAL_ID.fullmatch(key):
        raise ValueError("Invalid local ID")
    with state_lock(state):
        playback = read_state(state / "playback.json")
        background = current_background()
        if (playback.get("id") == key and background.exists()
                and playback.get("target") == str(background.resolve())):
            raise ValueError("Select another wallpaper before removing this one")
        folder = state / "videos"
        reference = folder / (key + ".json")
        if not reference.is_file():
            raise ValueError("Video not found")
        collections.update(state, ["discard", key])
        with (state / "favorites.lock").open("w") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            path = state / "favorites.json"
            favorites = read_favorites(path)
            if key in favorites:
                save_state(path, [item for item in favorites if item != key])
        history = playback.get("history", [])
        if playback.get("id") == key or key in history:
            if playback.get("id") == key:
                playback = {}
            playback["history"] = [item for item in history if item != key]
            save_state(state / "playback.json", playback)
        reference.unlink()
        (folder / (key + ".jpg")).unlink(missing_ok=True)
