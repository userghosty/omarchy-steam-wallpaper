"""Python helpers for the wallpaper widget's gradual migration."""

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
from core.wallpaper import local
from core.wallpaper.cache import enforce_cache_limit
from core.wallpaper.desktop import (
    Desktop, DesktopError, DesktopUnavailable, OmarchyUnavailable,
    PlaybackFailed, VIDEO_SUFFIXES, WallpaperMissing,
    layer_summary,
)
from core.wallpaper.renderer import MissingRenderer, SceneRenderer, UnsupportedRendererOptions
from core.wallpaper.state import WALLPAPER_ID, read_favorites, read_state, save_state
from core.wallpaper.video import prepare_video


HISTORY_LIMIT = 50
FAVORITE_ACTIONS = {"random-favorite", "next-favorite", "previous-favorite"}
STILL_SUFFIXES = {".jpg", ".jpeg", ".png", ".bmp", ".webp"}
THEME_CLIP_SUFFIXES = (".mp4", ".m4v", ".mov", ".webm", ".mkv", ".avi")


def history_ids(state):
    ids = state.get("history", [state.get("id")])
    if not isinstance(ids, list):
        return []
    return [key for key in ids if isinstance(key, str) and WALLPAPER_ID.fullmatch(key)][:HISTORY_LIMIT]


class Wallpaper(SceneRenderer):
    poll_interval = 0.1
    video_timeout = 20.0
    transition_timeout = 10.0
    layer_timeout = 8.0
    reconcile_timeout = 8.0
    background_timeout = 6.0

    def __init__(self, settings, desktop=None):
        self.settings = settings
        self.state = state_dir()
        self.background = current_background()
        self.playback = self.state / "playback.json"
        self.desktop = desktop if desktop is not None else Desktop()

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
        try:
            if not Path(target).is_file():
                return False
            if kind == "video":
                return self.video_status_ready(target) and self.video_layers_ready(target)
            if kind == "scene":
                return self.scene_ready(target)
        except (DesktopError, OSError, subprocess.SubprocessError):
            return False
        return False

    def active(self):
        state = self.read_playback()
        if not state.get("id") or not self.current_is(state.get("target")):
            return ""
        return state.get("id", "") if self.playback_confirmed(state) else ""

    def set_background(self, path):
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
        # Older versions stored the imported source as the desktop background.
        key = local.reference_id(Path(path))
        if (self.state / "videos" / (key + ".json")).is_file():
            return prepare_video(path, self.state, personal=True)
        return path

    def activate_video(self, target):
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
        self.desktop.require_shell()
        self.stop_scene()
        self.desktop.set_suspended(False)
        self.set_background(target)
        self.poll(
            lambda: self.static_layers_ready(target), self.transition_timeout,
            lambda: PlaybackFailed("The desktop did not confirm the still background"),
        )

    def activate_scene(self, item, target, renderer, assets, config):
        self.desktop.require_shell()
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

    def apply(self, item_id):
        if not WALLPAPER_ID.fullmatch(item_id):
            return ExitCode.FAILURE
        item = self.item(item_id)
        kind = item["kind"]
        if kind not in {"scene", "video"}:
            return ExitCode.UNSUPPORTED
        self.desktop.require_shell()
        current = self.current()
        saved = self.read_playback()
        previous = saved if (saved.get("id") and current and self.same_path(saved.get("target"), current)) else {}
        previous_id = previous.get("id", "")
        previous_kind = previous.get("kind", "")
        if not previous_kind and current and Path(current).suffix.lower() in VIDEO_SUFFIXES:
            previous_kind = "video"
        restore = previous.get("restore", current)
        if not isinstance(restore, str) or not Path(restore).is_file():
            restore = self.static_background(current)
        config = None
        if kind == "scene":
            renderer, assets = self.scene_tools()
            config = self.scene_config()
            self.validate_scene_options(renderer, config)
            target = self.scene_background(current)
        else:
            source = item.get("file")
            if not isinstance(source, str) or not Path(source).is_file():
                raise WallpaperMissing(f"Wallpaper source is missing: {source}")
            try:
                target = prepare_video(source, self.state, personal=bool(local.LOCAL_ID.fullmatch(item_id)))
            except FileNotFoundError as error:
                raise WallpaperMissing(f"Wallpaper source is missing: {source}") from error
            if not isinstance(target, str) or not Path(target).is_file():
                raise WallpaperMissing(f"Prepared wallpaper file is missing: {target}")
        self.state.mkdir(parents=True, exist_ok=True)
        try:
            if kind == "scene":
                self.activate_scene(item, target, renderer, assets, config)
            else:
                self.activate_video(target)
            confirmed = self.current()
            state = {"id": item_id, "kind": kind, "target": confirmed, "restore": restore}
            if config is not None:
                state["scene"] = config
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
        if not item_id:
            return self.apply(state["id"]) if state.get("id") else ExitCode.NO_SELECTION
        current = self.current()
        restore = state.get("restore", "")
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
        marker = read_state(self.state / "fullscreen.json")
        if (marker.get("mode") == "game" and marker.get("playback") == state
                and marker.get("poster") == target):
            return
        if not Path(target).is_file():
            return
        # A failed compositor query is not evidence that the renderer died.
        try:
            if self.scene_ready(target):
                return
            running = self.scene_active()
        except (DesktopUnavailable, OSError, subprocess.SubprocessError):
            return
        if running:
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
            with (self.state / "lock").open("w") as lock:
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
        with (self.state / "lock").open("w") as lock:
            try:
                fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
                fresh = self.read_playback()
                if (fresh.get("id") and self.current_is(fresh.get("target"))
                        and not self.playback_confirmed(fresh)):
                    self.reconcile(fresh)
            except BlockingIOError:
                pass

    def run(self, action, item_id=""):
        if action == "status":
            self.refresh_status()
            state = self.read_playback()
            if item_id == "--json":
                status = {"active": self.active(), "history": history_ids(state)}
                target = state.get("target")
                if (not status["active"] and state.get("id") and state.get("kind") in ("video", "scene")
                        and isinstance(target, str) and self.current_is(target) and Path(target).is_file()):
                    marker = read_state(self.state / "fullscreen.json")
                    if not (marker.get("mode") == "game" and marker.get("playback") == state):
                        status["retry"] = True
                print(json.dumps(status))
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
