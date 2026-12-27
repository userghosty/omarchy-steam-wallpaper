"""Read-only checks for playback on the active desktop and every monitor."""

import os
import subprocess
import time
from pathlib import Path

from core.wallpaper.desktop import (
    DesktopError, DesktopUnavailable, PlaybackFailed, layer_summary,
)


STILL_SUFFIXES = {".jpg", ".jpeg", ".png", ".bmp", ".webp"}
THEME_CLIP_SUFFIXES = (".mp4", ".m4v", ".mov", ".webm", ".mkv", ".avi")


class PlaybackVerification:
    """Check the current target, renderer and layers without switching wallpapers."""

    poll_interval = 0.1

    @staticmethod
    def same_path(value, target):
        if isinstance(value, os.PathLike):
            value = os.fspath(value)
        if isinstance(target, os.PathLike):
            target = os.fspath(target)
        if not isinstance(value, str) or not value or not isinstance(target, str) or not target:
            return False
        if value == target:
            return True
        try:
            return Path(value).resolve() == Path(target).resolve()
        except (OSError, RuntimeError):
            return os.path.normpath(value) == os.path.normpath(target)

    def current_is(self, target):
        return self.same_path(self.current(), target)

    def pause(self, seconds=None):
        delay = self.poll_interval if seconds is None else seconds
        if delay > 0:
            time.sleep(delay)

    def poll(self, check, timeout, failure):
        """Repeat a state check until it passes or the bounded wait expires."""
        deadline = time.monotonic() + max(0.0, timeout)
        last_unavailable = None
        while True:
            try:
                if check():
                    return True
                last_unavailable = None
            except DesktopUnavailable as error:
                last_unavailable = error
            if time.monotonic() >= deadline:
                break
            self.pause()
        if last_unavailable is not None:
            raise last_unavailable
        if callable(failure):
            raise failure()
        raise PlaybackFailed(str(failure))

    def try_poll(self, check, timeout):
        """Bounded reconciliation wait that never raises on a failed probe."""
        deadline = time.monotonic() + max(0.0, timeout)
        while True:
            try:
                if check():
                    return True
            except DesktopUnavailable:
                pass
            if time.monotonic() >= deadline:
                return False
            self.pause()

    def monitor_layers(self):
        names = self.desktop.monitor_names()
        if not names:
            raise DesktopUnavailable("No active monitors reported")
        entries = self.desktop.layer_entries()
        return [(name, layer_summary(entries.get(name, []))) for name in names]

    def owe_stopped(self):
        try:
            info = self.desktop.owe_status()
        except DesktopUnavailable:
            # The shell background layer is authoritative for stills and scenes.
            return True
        except DesktopError:
            return True
        if not isinstance(info, dict):
            return True
        return (not info.get("intro")
                and info.get("engine") != "renderer"
                and info.get("loaded_kind") != "video"
                and info.get("source_kind") != "video")

    def owe_playing(self):
        """Report whether OWE is still showing or preparing a video background."""
        try:
            info = self.desktop.owe_status()
        except DesktopUnavailable:
            return False
        except DesktopError:
            return True
        if not isinstance(info, dict):
            return True
        return bool(
            info.get("intro")
            or info.get("engine") == "renderer"
            or info.get("source_kind") == "video"
            or info.get("loaded_kind") == "video"
            or info.get("job_running")
        )

    def video_status_ready(self, target):
        if not self.omarchy:
            return self.current_is(target)
        if not self.current_is(target):
            return False
        info = self.desktop.owe_status()
        render = self.desktop.owe_render_status()
        if not isinstance(info, dict) or not isinstance(render, dict):
            return False
        if info.get("status") not in (None, "ok"):
            return False
        if not self.same_path(info.get("loaded_path"), target):
            return False
        if not self.same_path(info.get("source_path"), target):
            return False
        if info.get("engine") != "renderer":
            return False
        if not info.get("media_ready") or info.get("render_alive") is False:
            return False
        if info.get("job_running"):
            return False
        if render.get("status") not in (None, "ok"):
            return False
        if render.get("ready") is not True or render.get("kind") != "video":
            return False
        if not self.same_path(render.get("path"), target):
            return False
        if render.get("error"):
            return False
        if render.get("has_video") is False:
            return False
        try:
            outputs = int(render.get("outputs", 0))
        except (TypeError, ValueError):
            outputs = 0
        if outputs < 1:
            return False
        try:
            position = float(render.get("time_pos", 0))
        except (TypeError, ValueError):
            position = 0.0
        paused = bool(info.get("paused") or render.get("paused")
                      or info.get("manual_pause") or info.get("idle_pause"))
        if position <= 0 and not paused:
            return False
        return True

    def video_layers_ready(self, target):
        if not self.current_is(target):
            return False
        for _monitor, layers in self.monitor_layers():
            if not layers["owe"] or layers["shell"] or layers["scene"]:
                return False
        return True

    def theme_clips(self, target):
        """Return the native Omarchy intro/loop clips paired with a theme still."""
        result = {"intro": None, "loop": None}
        path = Path(target)
        if path.suffix.lower() not in STILL_SUFFIXES:
            return result
        for kind, folder in (("intro", "intros"), ("loop", "loops")):
            for suffix in THEME_CLIP_SUFFIXES:
                candidate = path.parent / folder / (path.stem + suffix)
                try:
                    if candidate.is_file():
                        result[kind] = str(candidate.resolve())
                        break
                except OSError:
                    continue
        return result

    def theme_playback_ready(self, target):
        """Verify native Omarchy theme intro/loop playback through OWE."""
        clips = self.theme_clips(target)
        available = {path for path in clips.values() if path}
        if not available:
            return False
        info = self.desktop.owe_status()
        render = self.desktop.owe_render_status()
        if not isinstance(info, dict) or not isinstance(render, dict):
            return False
        if info.get("status") not in (None, "ok"):
            return False
        if info.get("engine") != "renderer":
            return False
        if not info.get("media_ready") or info.get("render_alive") is False:
            return False
        if info.get("job_running"):
            return False
        if render.get("status") not in (None, "ok"):
            return False
        if render.get("ready") is not True or render.get("kind") != "video":
            return False
        if render.get("error") or render.get("has_video") is False:
            return False
        try:
            outputs = int(render.get("outputs", 0))
        except (TypeError, ValueError):
            outputs = 0
        if outputs < 1:
            return False
        try:
            position = float(render.get("time_pos", 0))
        except (TypeError, ValueError):
            position = 0.0
        paused = bool(info.get("paused") or render.get("paused")
                      or info.get("manual_pause") or info.get("idle_pause"))
        if position <= 0 and not paused:
            return False
        render_path = render.get("path")
        if not any(self.same_path(render_path, clip) for clip in available):
            return False
        source_path = info.get("source_path")
        loaded_path = info.get("loaded_path")
        if info.get("source_kind") not in (None, "still", "video"):
            return False
        if info.get("loaded_kind") not in (None, "", "still", "video"):
            return False
        if info.get("intro"):
            intro = clips["intro"]
            if not intro or not self.same_path(render_path, intro):
                return False
            allowed = {target, intro}
            if not any(self.same_path(source_path, item) for item in allowed):
                return False
            if loaded_path and not any(self.same_path(loaded_path, item) for item in available | allowed):
                return False
            return True
        expected = clips["loop"] or clips["intro"]
        if not self.same_path(render_path, expected):
            return False
        allowed = available | {target, expected}
        if not any(self.same_path(source_path, item) for item in allowed):
            return False
        if loaded_path and not any(self.same_path(loaded_path, item) for item in allowed):
            return False
        return True

    def static_layers_ready(self, target):
        if not self.current_is(target):
            return False
        layers = self.monitor_layers()
        if not layers:
            return False
        if all(info["shell"] and not info["clicks"] and not info["scene"]
               for _monitor, info in layers):
            return self.owe_stopped()
        if not any(self.theme_clips(target).values()):
            return False
        if not all(info["owe"] and not info["shell"] and not info["scene"]
                   for _monitor, info in layers):
            return False
        try:
            return self.theme_playback_ready(target)
        except DesktopUnavailable:
            return False

    def scene_service_active(self):
        try:
            return self.scene_active()
        except (OSError, subprocess.SubprocessError):
            return False

    def scene_ready(self, target):
        if not self.current_is(target):
            return False
        for _monitor, layers in self.monitor_layers():
            if not layers["shell"] or layers["clicks"] or not layers["scene"]:
                return False
        if not self.owe_stopped():
            return False
        return self.scene_service_active()

    def playback_confirmed(self, state):
        kind = state.get("kind")
        target = state.get("target")
        if not isinstance(target, str) or not target or not self.current_is(target):
            return False
        if not self.omarchy:
            return kind == "video" or (kind == "scene" and self.scene_active())
        try:
            if not Path(target).is_file():
                return False
            if kind == "video":
                return self.video_status_ready(target) and self.video_layers_ready(target)
            if kind == "scene":
                if state.get("scene", {}).get("layout") and state.get("layoutMonitors") != sorted(self.desktop.monitor_names()):
                    return False
                return self.scene_ready(target)
        except (DesktopError, OSError, subprocess.SubprocessError):
            return False
        return False

    def active(self):
        state = self.read_playback()
        if not state.get("id") or not self.current_is(state.get("target")):
            return ""
        return state.get("id", "") if self.playback_confirmed(state) else ""
