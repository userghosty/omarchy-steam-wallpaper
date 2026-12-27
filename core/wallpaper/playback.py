"""Coordinate wallpaper selection, activation and persistent playback state."""

from core.desktop import adapter, legacy
from core.errors import ExitCode

import fcntl
import json
import os
import random
import shutil
import subprocess
import sys
import time
from pathlib import Path

from core.steam import library
from core.paths import current_background, state_dir
from core.wallpaper import local, render_settings, scene_properties
from core.wallpaper.cache import enforce_cache_limit
from core.files import lock_file
from core.wallpaper.desktop import (
    Desktop, DesktopUnavailable, OmarchyUnavailable,
    PlaybackFailed, VIDEO_SUFFIXES, WallpaperMissing,
)
from core.wallpaper.recovery import PlaybackRecovery
from core.wallpaper.renderer import MissingRenderer, SceneRenderer, UnsupportedRendererOptions
from core.wallpaper.state import WALLPAPER_ID, read_fullscreen, read_favorites, read_state, recover_profile, same_selection, save_state
from core.wallpaper.verification import PlaybackVerification, STILL_SUFFIXES, THEME_CLIP_SUFFIXES
from core.wallpaper.video import prepare_video, video_settings


HISTORY_LIMIT = 50
FAVORITE_ACTIONS = {"random-favorite", "next-favorite", "previous-favorite"}


def history_ids(state):
    ids = state.get("history", [state.get("id")])
    if not isinstance(ids, list):
        return []
    return [key for key in ids if isinstance(key, str) and WALLPAPER_ID.fullmatch(key)][:HISTORY_LIMIT]


class Wallpaper(SceneRenderer, PlaybackVerification, PlaybackRecovery):
    """Public playback interface shared by the CLI and fullscreen handling."""

    video_timeout = 20.0
    transition_timeout = 10.0
    layer_timeout = 8.0
    background_timeout = 6.0

    def __init__(self, settings, desktop=None):
        self.settings = settings
        self.state = state_dir()
        self.background = current_background()
        self.playback = self.state / "playback.json"
        self.omarchy = legacy()
        self.desktop = desktop if desktop is not None else (Desktop() if self.omarchy else adapter())
        if not self.omarchy:
            self.unit = self.desktop.unit

    def check_session(self):
        if not self.omarchy:
            if not self.unit:
                raise RuntimeError("Playback requires a Hyprland session")
            self.desktop.check_owner(self.read_playback())

    def current(self):
        if not self.omarchy:
            return self.desktop.current(self)
        return str(self.background.resolve()) if self.background.exists() else ""

    def read_playback(self):
        return read_state(self.playback)

    def set_background(self, path):
        if not self.omarchy:
            return self.desktop.set_background(self, path)
        try:
            target = str(Path(path).resolve(strict=True))
        except FileNotFoundError as error:
            raise WallpaperMissing(f"Wallpaper file is missing: {path}") from error
        if self.current() == target:
            return
        try:
            subprocess.run(["omarchy", "theme", "bg", "set", target], check=True, timeout=12)
        except (OSError, subprocess.SubprocessError) as error:
            raise OmarchyUnavailable(f"Could not change the background: {error}") from error
        deadline = time.monotonic() + self.background_timeout
        while True:
            if self.current() == target:
                return
            if time.monotonic() >= deadline:
                break
            self.pause()
        raise PlaybackFailed("The background link did not change")

    def static_background(self, current):
        if not self.omarchy:
            return self.desktop.static_background(self, current)
        def image(path):
            return bool(path) and Path(path).suffix.lower() in {".jpg", ".jpeg", ".png", ".webp"} and Path(path).is_file()
        if image(current):
            return current
        fallback = self.settings.get("fallback", "")
        if isinstance(fallback, str) and Path(fallback).is_absolute() and image(fallback):
            return fallback
        backgrounds = self.background.parent / "theme/backgrounds"
        for path in sorted(backgrounds.glob("*")):
            if image(str(path)):
                return str(path)
        raise RuntimeError("No static background available")

    def item(self, item_id):
        if local.LOCAL_ID.fullmatch(item_id):
            found = local.items(self.state, item_id)
            if not found:
                reference = self.state / "videos" / (item_id + ".json")
                if reference.is_file():
                    try:
                        source = Path(read_state(reference)["file"])
                    except (KeyError, TypeError, ValueError, OSError):
                        source = None
                    if source is not None and not source.is_file():
                        raise WallpaperMissing(f"Video source is missing: {source}")
                raise RuntimeError("Wallpaper not found")
        else:
            found = library.items(library.steam_apps(self.settings), item_id)
        if not found:
            raise RuntimeError("Wallpaper not found")
        return found[0]

    def scene_background(self, current):
        """Pick a plain backdrop so scene activation never starts a theme intro."""
        if not self.omarchy:
            return self.desktop.scene_target(self, current)
        target = self.static_background(current)
        if not any(self.theme_clips(target).values()):
            return target
        source = Path(target)
        extension = source.suffix.lower()
        if extension not in STILL_SUFFIXES:
            extension = ".png"
        destination = (self.state / ("scene-backdrop" + extension)).resolve()
        temp = destination.with_name(destination.name + ".tmp")
        try:
            self.state.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(source, temp)
            os.replace(temp, destination)
        except OSError as error:
            try:
                temp.unlink(missing_ok=True)
            except OSError:
                pass
            raise PlaybackFailed(f"Could not prepare the scene background: {error}") from error
        return str(destination)

    def restore_target(self, path):
        if not path or path == "@scene":
            return path
        # Older versions stored the imported source as the desktop background.
        key = local.reference_id(Path(path))
        if (self.state / "videos" / (key + ".json")).is_file():
            return prepare_video(path, self.state, personal=True, settings=render_settings.get(self.state, key))
        return path

    def activate_video(self, target):
        if not self.omarchy:
            self.stop_scene()
            return self.set_background(target)
        self.desktop.require_shell()
        self.stop_scene()
        self.set_background(target)
        try:
            if not self.video_status_ready(target):
                self.desktop.owe_refresh()
        except DesktopUnavailable:
            pass
        self.poll(
            lambda: self.video_status_ready(target), self.video_timeout,
            lambda: PlaybackFailed("Video playback did not become ready"),
        )
        self.desktop.set_suspended(True)
        self.poll(
            lambda: self.video_status_ready(target) and self.video_layers_ready(target),
            self.layer_timeout,
            lambda: PlaybackFailed("The video layer is not visible above the shell background"),
        )

    def activate_static(self, target):
        if not self.omarchy:
            self.stop_scene()
            return self.set_background(target)
        self.desktop.require_shell()
        self.desktop.require_background()
        self.stop_scene()
        self.desktop.set_suspended(False)
        self.set_background(target)
        self.poll(
            lambda: self.static_layers_ready(target), self.transition_timeout,
            lambda: PlaybackFailed("The desktop did not confirm the still background"),
        )

    def activate_scene(self, item, target, renderer, assets, config):
        if not self.omarchy:
            self.stop_scene()
            self.start_scene(item["dir"], renderer, assets, config)
            return self.set_background(target)
        self.desktop.require_shell()
        self.desktop.require_background()
        self.stop_scene()
        try:
            self.start_scene(item["dir"], renderer, assets, config)
        except UnsupportedRendererOptions:
            raise
        except Exception as error:
            raise PlaybackFailed(f"Renderer failed to start: {error}") from error
        self.desktop.set_suspended(False)
        self.set_background(target)
        self.poll(
            lambda: self.scene_ready(target), self.transition_timeout,
            lambda: PlaybackFailed("The scene renderer did not appear on the desktop"),
        )

    def apply(self, item_id, *, override=None, before=None, layout=None, guard=None):
        if not WALLPAPER_ID.fullmatch(item_id):
            return ExitCode.FAILURE
        item = self.item(item_id)
        kind = item["kind"]
        if layout is not None:
            if not item.get("dir"):
                return ExitCode.UNSUPPORTED
            kind = "scene"
        if kind not in {"scene", "video"}:
            return ExitCode.UNSUPPORTED
        self.check_session()
        if self.omarchy:
            self.desktop.require_shell()
        current = self.current()
        saved = self.read_playback()
        previous = saved if (saved.get("id") and current and self.same_path(saved.get("target"), current)) else {}
        previous_id = previous.get("id", "")
        previous_kind = previous.get("kind", "")
        if not previous_kind and current and Path(current).suffix.lower() in VIDEO_SUFFIXES:
            previous_kind = "video"
        restore = previous.get("restore", current) if self.omarchy else ""
        if not isinstance(restore, str) or not Path(restore).is_file():
            restore = self.static_background(current)
        if override is not None and (previous_id != item_id or previous_kind != kind):
            return ExitCode.FAILURE
        preset = render_settings.get(self.state, item_id) if override is None else None
        if kind == "scene":
            if self.omarchy:
                self.desktop.require_background()
            renderer, assets = self.scene_tools()
            config = self.scene_config(override) if override is not None else self.scene_config()
            if preset and layout is None:
                config = {**config, **preset}
            if layout is not None:
                from core.wallpaper.monitor_layout import resolve
                resolve(self, layout)
                config["layout"] = layout
            if override is None and layout is None:
                properties = scene_properties.saved(self.state, item_id)
                if properties:
                    config["properties"] = properties
            self.validate_scene_options(renderer, config)
            target = self.scene_background(current)
        else:
            source = item.get("file")
            if not isinstance(source, str) or not Path(source).is_file():
                raise WallpaperMissing(f"Wallpaper source is missing: {source}")
            try:
                config = override if override is not None else preset or video_settings(self.state)
                target = prepare_video(source, self.state, personal=bool(local.LOCAL_ID.fullmatch(item_id)),
                                       settings=config)
            except FileNotFoundError as error:
                raise WallpaperMissing(f"Wallpaper source is missing: {source}") from error
            if not isinstance(target, str) or not Path(target).is_file():
                raise WallpaperMissing(f"Prepared wallpaper file is missing: {target}")
        # Video conversion may outlast a manual desktop change.
        if guard is not None and not guard():
            return ExitCode.BUSY
        if self.current() != current:
            return ExitCode.FAILURE
        self.state.mkdir(parents=True, exist_ok=True)
        try:
            if kind == "scene":
                self.activate_scene(item, target, renderer, assets, config)
            else:
                self.activate_video(target)
            confirmed = self.current()
            state = {"id": item_id, "kind": kind, "target": confirmed, "restore": restore}
            if not confirmed:
                raise PlaybackFailed("Wallpaper stopped before commit")
            if not self.omarchy:
                state["session"] = self.desktop.session
                state["generation"] = os.urandom(16).hex()
            state[kind] = config
            if layout is not None:
                state["layoutMonitors"] = sorted(self.desktop.monitor_names())
            if before is not None:
                state["beforeTune"] = before
            history = [key for key in history_ids(saved) if key != item_id]
            state["history"] = [item_id] + history[:HISTORY_LIMIT - 1]
            save_state(self.playback, state)
        except Exception:
            try:
                self.stop_scene()
            except Exception as error:
                print(f"Could not stop the failed scene: {error}", file=sys.stderr)
            try:
                self.restore_previous(current, previous_id, previous_kind, self.previous_scene_config(previous))
            except Exception as error:
                print(f"Could not restore previous wallpaper: {error}", file=sys.stderr)
            raise
        try:
            enforce_cache_limit(self.state)
        except (OSError, ValueError) as error:
            print(f"Could not enforce video cache limit: {error}", file=sys.stderr)
        return ExitCode.SUCCESS

    def switch_favorite(self, action):
        favorites = read_favorites(self.state / "favorites.json")
        if not favorites:
            return ExitCode.NO_FAVORITES
        active = self.active()
        apps = library.steam_apps(self.settings)
        if action == "random-favorite":
            random.shuffle(favorites)
        else:
            if action == "previous-favorite":
                favorites.reverse()
            if active in favorites:
                start = favorites.index(active) + 1
                favorites = favorites[start:] + favorites[:start]
        for item_id in favorites:
            if item_id == active:
                continue
            items = (local.items(self.state, item_id) if local.LOCAL_ID.fullmatch(item_id)
                     else library.items(apps, item_id))
            if items and items[0]["kind"] in {"scene", "video"}:
                return self.apply(item_id)
        return ExitCode.SUCCESS if active in favorites else ExitCode.NO_FAVORITES

    def toggle(self):
        item_id = self.active()
        state = self.read_playback()
        if not self.omarchy and self.unit and not item_id:
            marker = self.state / "fullscreen.json"
            read_fullscreen(marker)
            # A crash can leave an owned renderer between startup and state commit.
            if self.desktop.media_active() or self.scene_active():
                self.stop_scene()
                self.desktop.stop_media(self)
                marker.unlink(missing_ok=True)
                return ExitCode.SUCCESS
        if not item_id:
            return self.apply(state["id"], layout=state.get("scene", {}).get("layout")) if state.get("id") else ExitCode.NO_SELECTION
        current = self.current()
        restore = state.get("restore", "") if self.omarchy else ""
        if not isinstance(restore, str) or not Path(restore).is_file():
            restore = self.static_background(current)
        target = self.restore_target(restore)
        try:
            if Path(target).suffix.lower() in VIDEO_SUFFIXES:
                self.activate_video(target)
            else:
                self.activate_static(target)
        except Exception:
            try:
                self.restore_previous(current, item_id, state.get("kind", ""), self.previous_scene_config(state))
            except Exception as error:
                print(f"Could not restore previous wallpaper: {error}", file=sys.stderr)
            raise
        return ExitCode.SUCCESS

    def run(self, action, item_id=""):
        if action == "status":
            if self.omarchy:
                self.refresh_status()
            state = self.read_playback()
            if item_id == "--json":
                status = {"active": self.active(), "history": history_ids(state)}
                if state.get("scene", {}).get("layout") and (status["active"] or self.current_is(state.get("target"))):
                    status["monitorLayout"] = True
                target = state.get("target")
                if (not status["active"] and state.get("id") and state.get("kind") in ("video", "scene")
                        and isinstance(target, str) and self.current_is(target) and Path(target).is_file()):
                    marker = read_fullscreen(self.state / "fullscreen.json")
                    if not (marker.get("mode") == "game" and same_selection(marker.get("playback"), state)):
                        status["retry"] = True
                print(json.dumps(status))
            else:
                print(self.active(), end="")
            return ExitCode.SUCCESS
        self.state.mkdir(parents=True, exist_ok=True)
        with lock_file(self.state / "lock") as lock:
            try:
                fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError:
                return ExitCode.FAILURE
            recover_profile(self.state)
            self.check_session()
            if action in FAVORITE_ACTIONS:
                return self.switch_favorite(action)
            return self.apply(item_id) if action == "apply" else self.toggle()
