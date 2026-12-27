"""Rollback failed switches and reconcile saved wallpaper state on status checks."""

import fcntl
import subprocess
import sys
from pathlib import Path

from core.files import lock_file
from core.wallpaper.desktop import DesktopError, DesktopUnavailable, VIDEO_SUFFIXES, WallpaperMissing
from core.wallpaper.renderer import MissingRenderer
from core.wallpaper.state import read_fullscreen, same_selection, save_state


class PlaybackRecovery:
    """Use the player's activation and verification methods to recover saved playback."""

    reconcile_timeout = 8.0

    def previous_scene_config(self, state):
        config = state.get("scene")
        if not config:
            return None
        try:
            return self.scene_config(config)
        except (TypeError, ValueError):
            return None

    def restore_previous(self, current, previous_id, previous_kind, config=None):
        target = self.restore_target(current) if current else self.static_background(current)
        kind = previous_kind
        if not kind and Path(target).suffix.lower() in VIDEO_SUFFIXES:
            kind = "video"
        if kind == "scene":
            item = self.item(previous_id)
            renderer, assets = self.scene_tools()
            self.activate_scene(item, self.scene_background(target), renderer, assets, config)
        elif kind == "video":
            self.activate_video(target)
        else:
            self.activate_static(target)
        return target

    def release_manual_still(self, state):
        if state.get("kind") != "video":
            return
        current = self.current()
        if not current or Path(current).suffix.lower() in VIDEO_SUFFIXES:
            return
        try:
            layers = self.monitor_layers()
            if not any(info["clicks"] and not info["shell"] for _name, info in layers):
                return
            # A theme still can keep OWE active with native intro/loop clips;
            # releasing suspension then would cover that playback with the shell.
            if not self.owe_playing():
                self.desktop.set_suspended(False)
        except DesktopError:
            pass

    def reconcile_video(self, state, target):
        if not Path(target).is_file():
            return
        ready = self.try_poll(lambda: self.video_status_ready(target), self.reconcile_timeout)
        if not ready:
            try:
                self.desktop.require_shell()
                self.desktop.owe_refresh()
            except DesktopError:
                return
            ready = self.try_poll(lambda: self.video_status_ready(target), self.reconcile_timeout)
        if not ready:
            return
        try:
            if self.scene_active():
                self.stop_scene()
            self.desktop.set_suspended(True)
        except (DesktopError, OSError, subprocess.SubprocessError):
            return
        self.try_poll(
            lambda: self.video_status_ready(target) and self.video_layers_ready(target),
            self.reconcile_timeout,
        )

    def reconcile_scene(self, state, target):
        # Without a separate poster, game mode keeps the scene's backdrop.
        # Only fullscreen.resume should restart this intentionally stopped scene.
        marker = read_fullscreen(self.state / "fullscreen.json")
        if (marker.get("mode") == "game" and same_selection(marker.get("playback"), state)
                and marker.get("poster") == target):
            return
        if not Path(target).is_file():
            return
        # A failed compositor query is not evidence that the renderer died.
        try:
            layout = state.get("scene", {}).get("layout")
            monitors = sorted(self.desktop.monitor_names()) if layout else []
            changed = bool(layout and monitors and state.get("layoutMonitors") != monitors)
            if self.scene_ready(target) and not changed:
                return
            running = self.scene_active()
        except (DesktopUnavailable, OSError, subprocess.SubprocessError):
            return
        if running and not changed:
            try:
                self.desktop.require_shell()
                self.desktop.set_suspended(False)
            except DesktopError:
                return
            if self.try_poll(lambda: self.scene_ready(target), self.reconcile_timeout):
                return
        try:
            item = self.item(state.get("id", ""))
            renderer, assets = self.scene_tools()
            config = self.previous_scene_config(state)
            self.monitor_layers()
            if self.current_is(target):
                self.activate_scene(item, target, renderer, assets, config)
                if layout:
                    state["layoutMonitors"] = monitors
                    save_state(self.playback, state)
        except (MissingRenderer, WallpaperMissing):
            return
        except Exception as error:
            print(f"Could not restore scene wallpaper: {error}", file=sys.stderr)

    def reconcile(self, state):
        current = self.current()
        target = state.get("target")
        if not state.get("id") or not isinstance(target, str) or not self.current_is(target):
            return
        try:
            if state.get("kind") == "video":
                self.reconcile_video(state, target)
            elif state.get("kind") == "scene":
                self.reconcile_scene(state, target)
        except DesktopError:
            pass

    def refresh_status(self):
        state = self.read_playback()
        target = state.get("target")
        current = self.current()
        if not self.state.is_dir() or not isinstance(target, str) or not target:
            return
        if not self.current_is(target):
            with lock_file(self.state / "lock") as lock:
                try:
                    fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
                    fresh = self.read_playback()
                    if fresh.get("target") and not self.current_is(fresh["target"]):
                        try:
                            self.stop_scene()
                        except (OSError, subprocess.SubprocessError) as error:
                            print(f"Could not stop the scene renderer: {error}", file=sys.stderr)
                        self.release_manual_still(fresh)
                except BlockingIOError:
                    pass
            return
        if self.playback_confirmed(state):
            return
        with lock_file(self.state / "lock") as lock:
            try:
                fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
                fresh = self.read_playback()
                if (fresh.get("id") and self.current_is(fresh.get("target"))
                        and not self.playback_confirmed(fresh)):
                    self.reconcile(fresh)
            except BlockingIOError:
                pass
