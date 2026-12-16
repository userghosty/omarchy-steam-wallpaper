"""Python helpers for the wallpaper widget's gradual migration."""

from core.errors import ExitCode

import fcntl
import json
import os
import random
import subprocess
import sys
import time
from pathlib import Path

from core.steam import library
from core.paths import current_background, state_dir
from core.wallpaper.renderer import MissingRenderer, SceneRenderer
from core.wallpaper import local
from core.wallpaper.state import WALLPAPER_ID, read_favorites, read_state, save_state
from core.wallpaper.video import enforce_cache_limit, prepare_video


HISTORY_LIMIT = 50
FAVORITE_ACTIONS = {"random-favorite", "next-favorite", "previous-favorite"}


def history_ids(state):
    ids = state.get("history", [state.get("id")])
    if not isinstance(ids, list):
        return []
    return [key for key in ids if isinstance(key, str) and WALLPAPER_ID.fullmatch(key)][:HISTORY_LIMIT]


class Wallpaper(SceneRenderer):

    def __init__(self, settings):
        self.settings = settings
        self.state = state_dir()
        self.background = current_background()
        self.playback = self.state / "playback.json"

    def current(self):
        return str(self.background.resolve()) if self.background.exists() else ""

    def read_playback(self):
        return read_state(self.playback)

    def previous_scene_config(self, state):
        config = state.get("scene")
        if not config:
            return None
        try:
            return self.scene_config(config)
        except (TypeError, ValueError):
            return None

    def active(self):
        state = self.read_playback()
        if state.get("target") != self.current() or not state.get("target"):
            return ""
        if state.get("kind") == "scene" and not self.scene_active():
            return ""
        return state.get("id", "")

    def set_background(self, path):
        target = str(Path(path).resolve(strict=True))
        if self.current() == target:
            return
        subprocess.run(["omarchy", "theme", "bg", "set", target], check=True, timeout=12)
        for _ in range(50):
            if self.current() == target:
                return
            time.sleep(0.1)
        raise RuntimeError("Background did not change")

    def static_background(self, current):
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
        else:
            found = library.items(library.steam_apps(self.settings), item_id)
        if not found:
            raise RuntimeError("Wallpaper not found")
        return found[0]

    def restore_target(self, path):
        # Older versions stored the imported source as the desktop background.
        key = local.reference_id(Path(path))
        if (self.state / "videos" / (key + ".json")).is_file():
            return prepare_video(path, self.state, personal=True)
        return path

    def restore_previous(self, current, previous_id, previous_kind, config=None):
        self.set_background(self.restore_target(current))
        if previous_kind == "scene":
            item = self.item(previous_id)
            renderer, assets = self.scene_tools()
            self.start_scene(item["dir"], renderer, assets, config)

    def apply(self, item_id):
        if not WALLPAPER_ID.fullmatch(item_id):
            return ExitCode.FAILURE
        item = self.item(item_id)
        kind = item["kind"]
        if kind not in {"scene", "video"}:
            return ExitCode.UNSUPPORTED
        current = self.current()
        previous_id = self.active()
        saved = self.read_playback()
        old = saved if previous_id else {}
        restore = old.get("restore", current)
        if not Path(restore).is_file():
            restore = self.static_background(current)
        config = None
        if kind == "scene":
            renderer, assets = self.scene_tools()
            config = self.scene_config()
            self.validate_scene_options(renderer, config)
            target = self.static_background(current)
        else:
            target = prepare_video(item["file"], self.state, personal=bool(local.LOCAL_ID.fullmatch(item_id)))
        self.state.mkdir(parents=True, exist_ok=True)
        self.stop_scene()
        try:
            if kind == "scene":
                self.start_scene(item["dir"], renderer, assets, config)
            self.set_background(target)
            state = {"id": item_id, "kind": kind, "target": self.current(), "restore": restore}
            if config is not None:
                state["scene"] = config
            history = [key for key in history_ids(saved) if key != item_id]
            state["history"] = [item_id] + history[:HISTORY_LIMIT - 1]
            save_state(self.playback, state)
        except Exception:
            self.stop_scene()
            try:
                self.restore_previous(current, previous_id, old.get("kind", ""), self.previous_scene_config(old))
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
        if not item_id:
            return self.apply(state["id"]) if state.get("id") else ExitCode.NO_SELECTION
        current = self.current()
        restore = state.get("restore", "")
        if not Path(restore).is_file():
            restore = self.static_background(current)
        restore = self.restore_target(restore)
        self.stop_scene()
        try:
            self.set_background(restore)
        except Exception:
            try:
                self.restore_previous(current, item_id, state.get("kind", ""), self.previous_scene_config(state))
            except Exception as error:
                print(f"Could not restore previous wallpaper: {error}", file=sys.stderr)
            raise
        return ExitCode.SUCCESS

    def run(self, action, item_id=""):
        if action == "status":
            state = self.read_playback()
            if state.get("target") and state["target"] != self.current() and self.state.is_dir():
                with (self.state / "lock").open("w") as lock:
                    try:
                        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
                        if self.read_playback().get("target") != self.current():
                            self.stop_scene()
                    except BlockingIOError:
                        pass
            if item_id == "--json":
                print(json.dumps({"active": self.active(), "history": history_ids(state)}))
            else:
                print(self.active(), end="")
            return ExitCode.SUCCESS
        self.state.mkdir(parents=True, exist_ok=True)
        with (self.state / "lock").open("w") as lock:
            try:
                fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError:
                return ExitCode.FAILURE
            if action in FAVORITE_ACTIONS:
                return self.switch_favorite(action)
            return self.apply(item_id) if action == "apply" else self.toggle()
