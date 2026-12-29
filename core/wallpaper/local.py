"""Manage local video references and plugin-generated previews."""

import fcntl
import hashlib
import itertools
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path
from urllib.parse import unquote, urlsplit

from core.desktop import adapter, legacy
from core.files import lock_file
from core.paths import current_background
from core.wallpaper import collections, exports
from core.wallpaper.state import read_favorites, read_fullscreen, same_selection, read_state, save_state, state_lock
from core.wallpaper.video import LOCAL_INPUT

LOCAL_ID = re.compile(r"local-[a-f0-9]{64}")


def reference_id(source):
    return "local-" + hashlib.sha256(bytes(source)).hexdigest()


def import_generated(state, output, destination):
    # Both paths are on the same filesystem. Link without replacing a concurrent export.
    for index in itertools.count(1):
        path = destination if index == 1 else destination.with_name(
            f"{destination.stem}-{index}{destination.suffix}")
        try:
            os.link(output, path)
        except FileExistsError:
            continue
        with output.open("rb") as source:
            output.unlink()
            info = os.fstat(source.fileno())
            try:
                result = import_video(state, str(path))
            except BaseException:
                if path.exists() and os.path.samestat(info, path.lstat()):
                    path.unlink()
                raise
            try:
                exports.remember(state, reference_id(path.resolve()), info)
            except OSError as error:
                print(f"Export protected from cleanup: {error}", file=sys.stderr)
            return result


def import_video(state, value):
    if value.startswith("file:"):
        url = urlsplit(value)
        if url.netloc not in ("", "localhost"):
            raise ValueError("Expected a local file")
        value = unquote(url.path)
    source = Path(value).resolve(strict=True)
    if not source.is_file() or source.suffix.lower() not in {".mp4", ".webm", ".mkv"}:
        raise ValueError("Unsupported video")
    key = reference_id(source)
    folder = state / "videos"
    if folder.is_symlink():
        raise ValueError("Refusing a linked video library")
    folder.mkdir(parents=True, exist_ok=True)
    # Qt cannot apply the input restrictions. Only expose generated media to it.
    with tempfile.TemporaryDirectory(dir=folder) as temp:
        still = Path(temp) / "preview.jpg"
        clip = Path(temp) / "preview.mp4"
        scale = "scale=480:270:force_original_aspect_ratio=decrease:force_divisible_by=2"
        subprocess.run([
            "ffmpeg", "-nostdin", "-v", "error", *LOCAL_INPUT, "-i", str(source),
            "-map", "0:V:0", "-frames:v", "1", "-vf", scale, str(still),
            "-map", "0:V:0", "-t", "6", "-an", "-map_metadata", "-1", "-map_chapters", "-1",
            "-vf", scale + ",fps=15", "-c:v", "libx264", "-pix_fmt", "yuv420p", str(clip),
        ], capture_output=True, check=True, timeout=30)
        if not still.is_file() or not clip.is_file() or not clip.stat().st_size:
            raise ValueError("No video frame")
        with state_lock(state):
            still.replace(folder / (key + ".jpg"))
            clip.replace(folder / (key + ".mp4"))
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
        preview = path.with_suffix(".mp4")
        rows.append({"previewFile": str(preview) if preview.is_file() and not preview.is_symlink() else "",
                     "workshopId": path.stem, "personal": True, "kind": "video",
                     "title": source.stem, "file": str(source), "missing": not available,
                     "thumb": str(path.with_suffix(".jpg"))})
    return sorted(rows, key=lambda row: row["title"].casefold())


def remove_video(state, key):
    if not LOCAL_ID.fullmatch(key):
        raise ValueError("Invalid local ID")
    with state_lock(state):
        playback = read_state(state / "playback.json")
        folder = state / "videos"
        if folder.is_symlink():
            raise ValueError("Refusing a linked video library")
        if not isinstance(playback, dict):
            raise ValueError("Invalid playback state")
        if playback.get("id") == key:
            background = current_background()
            marker_path = state / "fullscreen.json"
            marker = read_fullscreen(marker_path)
            suspended = same_selection(marker.get("playback"), playback)
            desktop = adapter()
            if not legacy() and desktop.unit:
                desktop.check_owner(playback)
                if desktop.media_active():
                    raise ValueError("Select another wallpaper before removing this one")
                # A dead service can leave a stale current link and pause marker.
                if background.is_symlink():
                    background.unlink()
                if suspended:
                    marker_path.unlink(missing_ok=True)
            elif suspended or (background.exists() and playback.get("target") == str(background.resolve())):
                raise ValueError("Select another wallpaper before removing this one")
        reference = folder / (key + ".json")
        if not reference.is_file():
            raise ValueError("Video not found")
        collections.update(state, ["discard", key])
        with lock_file(state / "favorites.lock") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            path = state / "favorites.json"
            favorites = read_favorites(path)
            if key in favorites:
                save_state(path, [item for item in favorites if item != key])
        forget_playback(state, playback, key)
        reference.unlink()
        (folder / (key + ".jpg")).unlink(missing_ok=True)
        (folder / (key + ".mp4")).unlink(missing_ok=True)


def forget_playback(state, playback, key):
    history = playback.get("history", [])
    if playback.get("id") == key or key in history:
        if playback.get("id") == key:
            playback = {}
        playback["history"] = [item for item in history if item != key]
        save_state(state / "playback.json", playback)
