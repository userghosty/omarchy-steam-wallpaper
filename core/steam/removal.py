"""Preview and remove a single managed Workshop installation."""

import fcntl
import hashlib
import shutil
from pathlib import Path

from core.constants import APP_ID
from core.files import lock_file
from core.paths import portable_tool
from core.steam import library, queue
from core.wallpaper.cache import cache_files, protected_cache_files
from core.wallpaper.fullscreen import resume
from core.wallpaper.local import forget_playback
from core.wallpaper.state import read_fullscreen, read_state, save_state, state_lock
from core.wallpaper.video import cache_key


def managed_directory(player, key):
    if not library.ITEM_ID.fullmatch(key):
        raise ValueError("Invalid Workshop ID")
    item = player.item(key)
    folder = Path(item["dir"])
    for root in (player.state, portable_tool("steamcmd").parent):
        workshop = root / "steamapps/workshop"
        expected = workshop / "content" / APP_ID / key
        if folder == expected and expected.resolve(strict=True) == expected:
            if root / "steamapps" in library.steam_apps(player.settings, shared_only=True):
                raise ValueError("Shared Steam library")
            if (workshop / "downloads" / APP_ID / key).exists():
                raise ValueError("Download pending")
            return item, folder
    raise ValueError("External Steam library")


def video_copies(state, item):
    if item["kind"] != "video":
        return []
    source = Path(item["file"]).resolve(strict=True)
    info = source.stat()
    names = {cache_key([str(source), info.st_size, info.st_mtime_ns, fps, quality])
             for fps in (15, 30, 60, 120) for quality in ("full", "half", "quarter")}
    return [p for p in cache_files(state) if p.stem in names and p.suffix in (".mp4", ".mkv")]


def selected(data, key):
    return data.get("id") == key or key in data.get("scene", {}).get("layout", {}).values()


def detach(player, key, folder, copies):
    state = player.state
    playback = player.read_playback()
    marker = state / "fullscreen.json"
    parked = read_fullscreen(marker)
    layout_file = state / "monitor-layout.json"
    layout = read_state(layout_file)
    if selected(playback, key):
        player.check_session()
        if player.current_is(playback.get("target")) or selected(parked.get("playback", {}), key):
            target = player.static_background("")
            if target and Path(target).resolve().is_relative_to(folder):
                raise ValueError("Unsafe fallback")
            player.activate_static(target)
        if playback.get("id") != key:
            playback = {"history": playback.get("history", [])}
            save_state(player.playback, playback)
    if selected(parked.get("playback", {}), key):
        if parked.get("override"):
            resume(player, marker, parked, playback)
        else:
            marker.unlink()
    forget_playback(state, playback, key)
    if key in layout.values():
        save_state(layout_file, {name: value for name, value in layout.items() if value != key})
    current = player.current()
    if current and Path(current).resolve().is_relative_to(folder):
        raise ValueError("Wallpaper still active")
    if set(copies) & protected_cache_files(state):
        raise ValueError("Cache still in use")


def remove(player, key, confirmation=None):
    state = player.state
    with state_lock(state), lock_file(state / "download.lock") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        if any(job["itemId"] == key for job in queue.load(state / "download-queue.json")["jobs"]):
            raise ValueError("Queued wallpaper")
        item, folder = managed_directory(player, key)
        copies = video_copies(state, item)
        for ref in (state / "videos").glob("local-*.json"):
            path = Path(read_state(ref)["file"]).resolve()
            if path.is_relative_to(folder) or path in copies:
                raise ValueError("Imported source")
        digest = hashlib.sha256(str(folder).encode())
        size = 0
        for path in [folder, *sorted(folder.rglob("*")), *copies]:
            if path.is_symlink() or path.is_mount() or not (path.is_dir() or path.is_file()):
                raise ValueError("Unsafe Workshop entry")
            info = path.stat()
            digest.update(repr((str(path), info.st_ino, info.st_ctime_ns, info.st_size)).encode())
            if path.is_file():
                size += info.st_size
        result = dict(title=item["title"], bytes=size, token=digest.hexdigest())
        if confirmation is None:
            return result
        if confirmation != result["token"]:
            raise ValueError("Installation changed")
        detach(player, key, folder, copies)
        shutil.rmtree(folder)
        for path in copies:
            path.unlink(missing_ok=True)
        return result
