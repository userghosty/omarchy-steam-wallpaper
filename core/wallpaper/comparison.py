"""Temporarily play a verified export without changing playback history."""

import re
import signal
import sys
import time
from contextlib import redirect_stdout
from pathlib import Path

from core.wallpaper import benchmark, exports, local, render_settings
from core.wallpaper.desktop import VIDEO_SUFFIXES
from core.wallpaper.state import read_state, state_lock
from core.wallpaper.video import prepare_video


def versions(state, scene):
    folder = state / "optimized"
    if folder.is_symlink() or not re.fullmatch(r"[0-9]+", scene):
        return []
    names = read_state(state / "names.json")
    choices = []
    for row in local.items(state):
        path = Path(row["file"])
        key = row["workshopId"]
        if (row["missing"] or path.parent != folder or path.is_symlink()
                or not re.fullmatch(rf"(Recorded|Optimized|Trim|Loop)-{scene}(-[a-z0-9-]+)?\.mp4", path.name)
                or local.reference_id(path) != key):
            continue
        try:
            meta = read_state(state / "export-metadata" / (key + ".json"))
            if isinstance(meta, dict) and meta.get("signature") == exports.signature(path.stat()):
                choices.append({"value": key, "label": names.get(key) or path.stem})
        except (OSError, ValueError):
            continue
    return choices


def compare(player, stamp, key, cancelled):
    with state_lock(player.state):
        state = player.read_playback()
        scene = state.get("id", "")
        if (not stamp or stamp != benchmark.revision(player) or state.get("kind") != "scene"
                or not state.get("scene") or not scene or player.active() != scene
                or key not in [v["value"] for v in versions(player.state, scene)]):
            return {"error": "benchChanged"}
        original = player.current()
        item = player.item(scene)
        renderer, assets = player.scene_tools()
        config = player.scene_config(state["scene"])
        player.validate_scene_options(renderer, config)
        # Prepare local input with the same restrictions as normal playback.
        with redirect_stdout(sys.stderr):
            target = prepare_video(player.item(key)["file"], player.state, personal=True,
                                   settings=render_settings.get(player.state, key))
        if cancelled() or player.active() != scene or player.current() != original:
            return {"error": "benchChanged"}
        try:
            player.activate_video(target)
            time.sleep(1)
            result = benchmark.run(cancelled=cancelled)
            if result.get("overlap") or not player.video_status_ready(target):
                return {"error": "benchChanged"}
            return result
        finally:
            # Leave a manual desktop change alone, including one made during sampling.
            current = player.current()
            if current in (target, original):
                player.activate_scene(item, original, renderer, assets, config)
            elif current and Path(current).suffix.lower() not in VIDEO_SUFFIXES:
                player.desktop.set_suspended(False)


def run(player, stamp, key):
    stopped = False

    def stop(*_):
        nonlocal stopped
        stopped = True

    previous = signal.signal(signal.SIGTERM, stop)
    try:
        return compare(player, stamp, key, lambda: stopped)
    finally:
        signal.signal(signal.SIGTERM, previous)
