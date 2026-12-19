"""Temporarily replace plugin wallpapers while a visible window is fullscreen."""

import json
import os
import signal
import time
import subprocess
from pathlib import Path

from core.wallpaper.desktop import DesktopUnavailable
from core.wallpaper.options import load
from core.wallpaper.state import read_state, save_state, state_lock
from core.wallpaper.video import LOCAL_INPUT


def fullscreen_visible():
    def query(command):
        return json.loads(subprocess.check_output(["hyprctl", command, "-j"], timeout=3))

    # The poster and the renderer are global. Never unload them for just
    # one covered output. A special workspace sits above its regular one.
    try:
        visible = set()
        for screen in query("monitors"):
            if screen.get("disabled") or screen.get("dpmsStatus") is False:
                continue
            if screen.get("mirrorOf") not in (None, "", "none"):
                continue
            special = screen.get("specialWorkspace") or {}
            visible.add(special.get("id") or screen["activeWorkspace"]["id"])
        if not visible:
            raise DesktopUnavailable("No visible Hyprland outputs")
        covered = {window["workspace"]["id"] for window in query("clients")
                   if window.get("fullscreen") == 2 and window.get("mapped")
                   and not window.get("hidden")}
        return visible.issubset(covered)
    except (OSError, ValueError, KeyError, TypeError, AttributeError, subprocess.SubprocessError) as error:
        raise DesktopUnavailable("Cannot determine fullscreen state") from error


def video_frame(source, path):
    subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-y", *LOCAL_INPUT, "-i", source,
                    "-map", "0:V:0", "-frames:v", "1", "-vf", "scale=1920:-2", str(path)],
                   timeout=15, check=True)


def release_parked_renderer(poster):
    # OWE keeps the decoder warm even after the shell takes over a still.
    try:
        daemon = int(subprocess.check_output(
            ["systemctl", "--user", "show", "owed.service", "-p", "MainPID", "--value"], timeout=3))
        if daemon <= 0:
            return
        children = Path(f"/proc/{daemon}/task/{daemon}/children").read_text().split()
        for child in children:
            fd = os.pidfd_open(int(child))
            try:
                if Path(f"/proc/{child}/exe").resolve() != Path("/usr/bin/owe-render"):
                    continue
                for _ in range(12):
                    info = json.loads(subprocess.check_output(["owe", "status"], timeout=2))
                    if (info.get("source_path") == str(poster) and info.get("engine") == "shell"
                            and info.get("source_kind") == "still" and not info.get("loaded_path")
                            and info.get("media_ready") and not info.get("intro")):
                        signal.pidfd_send_signal(fd, signal.SIGTERM)
                        return
                    time.sleep(0.15)
            finally:
                os.close(fd)
    except (OSError, ValueError, subprocess.SubprocessError):
        # Other backends may have no OWE service or already released the video.
        return


def resume(player, marker, saved, state):
    if saved.get("override"):
        subprocess.run(["owe", "always-animate", "off"], check=True, timeout=4)
    elif (player.current() == saved["poster"] and saved["playback"] == state):
        if state["kind"] == "video":
            target = str(player.restore_target(state["target"]))
            if player.current() == saved["poster"]:
                player.activate_video(target)
                if target != state["target"]:
                    save_state(player.playback, dict(state, target=target))
        else:
            player.restore_previous(state["target"], state["id"], "scene", player.previous_scene_config(state))
    marker.unlink(missing_ok=True)


def sync(player, fullscreen):
    with state_lock(player.state):
        mode = load(player.state / "scene-options.json")["fullscreen"]
        marker = player.state / "fullscreen.json"
        saved = read_state(marker)
        state = player.read_playback()
        if saved:
            if fullscreen and saved["mode"] == mode and saved["playback"] == state:
                if player.current() == saved["poster"]:
                    return
            resume(player, marker, saved, state)
        if not fullscreen or not player.active():
            return
        target = state["target"]
        if mode == "continue" and state["kind"] == "video":
            info = json.loads(subprocess.check_output(["owe", "status"], timeout=4))
            if info.get("always_animate") or info.get("manual_pause"):
                return
            save_state(marker, dict(mode=mode, playback=state, poster=target, override=True))
            subprocess.run(["owe", "always-animate", "on"], check=True, timeout=4)
        elif mode == "game":
            poster = player.state / "game-frame.png"
            if state["kind"] == "scene":
                poster = player.state / "scene-frame.png"
                if state.get("scene", {}).get("options", {}).get("fullscreen") != "game" or not poster.is_file():
                    poster = Path(target)
            else:
                video_frame(target, poster)
            if player.current() != target or not poster.is_file():
                return
            save_state(marker, dict(mode=mode, playback=state, poster=str(poster)))
            try:
                if state["kind"] == "scene":
                    player.stop_scene()
                player.activate_static(poster)
            except Exception:
                try:
                    player.restore_previous(state["target"], state["id"], state["kind"],
                                            player.previous_scene_config(state))
                    marker.unlink(missing_ok=True)
                except Exception:
                    pass
                raise
            release_parked_renderer(poster)
