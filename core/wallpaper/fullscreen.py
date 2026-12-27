"""Temporarily replace plugin wallpapers while a visible window is fullscreen."""

import json
import os
import signal
import tempfile
import time
import subprocess
from pathlib import Path

from core.desktop import legacy
from core.wallpaper.desktop import DesktopUnavailable
from core.wallpaper.options import load
from core.wallpaper.state import read_fullscreen, same_selection, save_state, state_lock
from core.wallpaper.video import LOCAL_INPUT


def fullscreen_visible():
    def query(command):
        return json.loads(subprocess.check_output(["hyprctl", command, "-j"], timeout=3))

    # Omarchy requires all visible outputs. Standalone reacts to any covered
    # output. A special workspace sits above its regular one.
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
        return visible.issubset(covered) if legacy() else bool(visible & covered)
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
    if saved.get("paused"):
        if same_selection(saved["playback"], state) and player.current() == saved["poster"]:
            player.desktop.pause(False)
    elif saved.get("override") and legacy():
        subprocess.run(["owe", "always-animate", "off"], check=True, timeout=4)
    elif (player.current() == saved["poster"] and same_selection(saved["playback"], state)):
        if state["kind"] == "video":
            target = str(player.restore_target(state["target"]))
            if player.current() == saved["poster"]:
                if legacy():
                    player.activate_video(target)
                else:
                    player.set_background(target)
                if target != state["target"]:
                    save_state(player.playback, dict(state, target=target))
        else:
            player.restore_previous(state["target"], state["id"], "scene", player.previous_scene_config(state))
    marker.unlink(missing_ok=True)


def finish_transition(player, marker, saved):
    """Repeat an idempotent operation if its controller died before acknowledgement."""
    if saved.get("paused"):
        player.desktop.pause(True)
    elif saved.get("override"):
        subprocess.run(["owe", "always-animate", "on"], check=True, timeout=4)
    elif legacy():
        release_parked_renderer(Path(saved["poster"]))
    elif saved["playback"]["kind"] == "scene":
        player.stop_scene()
    saved.pop("pending", None)
    save_state(marker, saved)


def sync(player, fullscreen=None):
    with state_lock(player.state):
        if fullscreen is None:
            fullscreen = fullscreen_visible()
        mode = load(player.state / "scene-options.json")["fullscreen"]
        marker = player.state / "fullscreen.json"
        saved = read_fullscreen(marker)
        state = player.read_playback()
        if not legacy() and state.get("session", player.desktop.session) != player.desktop.session:
            return
        if saved:
            if fullscreen and saved["mode"] == mode and same_selection(saved["playback"], state):
                if player.current() == saved["poster"]:
                    if saved.get("pending"):
                        finish_transition(player, marker, saved)
                    return
            resume(player, marker, saved, state)
        if not fullscreen or not player.active():
            return
        target = state["target"]
        if mode == "pause" and not legacy() and state["kind"] == "video":
            saved = dict(mode=mode, playback=state, poster=target, paused=True, pending=True)
            save_state(marker, saved)
            finish_transition(player, marker, saved)
        elif mode == "continue" and legacy() and state["kind"] == "video":
            info = json.loads(subprocess.check_output(["owe", "status"], timeout=4))
            if info.get("always_animate") or info.get("manual_pause"):
                return
            saved = dict(mode=mode, playback=state, poster=target, override=True, pending=True)
            save_state(marker, saved)
            finish_transition(player, marker, saved)
        elif mode == "game":
            poster = player.state / "game-frame.png"
            if state["kind"] == "scene":
                poster = player.state / "scene-frame.png"
                if state.get("scene", {}).get("options", {}).get("fullscreen") != "game" or not poster.is_file():
                    poster = Path(target)
            else:
                with tempfile.TemporaryDirectory(dir=player.state) as folder:
                    pending = Path(folder) / "frame.png"
                    video_frame(target, pending)
                    pending.replace(poster)
            if player.current() != target or not poster.is_file():
                return
            saved = dict(mode=mode, playback=state, poster=str(poster), pending=True)
            save_state(marker, saved)
            try:
                if legacy():
                    if state["kind"] == "scene":
                        player.stop_scene()
                    player.activate_static(poster)
                else:
                    player.set_background(poster)
            except Exception:
                if legacy():
                    try:
                        player.restore_previous(target, state["id"], state["kind"], player.previous_scene_config(state))
                        marker.unlink(missing_ok=True)
                    except Exception:
                        pass
                elif player.current() != str(poster):
                    marker.unlink(missing_ok=True)
                    if not legacy() and state["kind"] == "video":
                        player.set_background(target)
                raise
            finish_transition(player, marker, saved)
