"""Command interface used by the Omarchy widget."""

from core.files import lock_file
from core.desktop import legacy, profile
from core.errors import ExitCode

import os
import fcntl
import json
import subprocess
import sys
from pathlib import Path

from core.wallpaper import local, playback as backend, render_settings
from core.wallpaper.desktop import BackgroundDisabled, DesktopUnavailable, PlaybackFailed, WallpaperMissing
from core.wallpaper.state import PROFILE_JOURNAL, CacheBusy, WALLPAPER_ID, state_lock
from core.wallpaper.renderer import UnsupportedRendererOptions
from core.wallpaper.video import ConversionCancelled
from core.steam import library
from core.steam import catalog
from core.steam import downloads as steam_download
from core.steam import auth as steam_signin
from core.config import ConfigError, load_settings
from core.paths import config_file, state_dir


def main():
    action = sys.argv[1] if len(sys.argv) > 1 else ""
    renderer_actions = {"apply", "toggle", "status", "fullscreen-sync", "playlist-tick",
                        "schedule-tick", "theme-tick", "monitor-layout-apply",
                        "benchmark-tune", "benchmark-compare"}
    if (action in renderer_actions or action in backend.FAVORITE_ACTIONS) and profile() != "offline":
        from core.hyprland import renderer_access
        with renderer_access(legacy()):
            return dispatch(action)
    return dispatch(action)


def dispatch(action):
    config = config_file()
    state = state_dir()
    if (state / PROFILE_JOURNAL).exists() and action in ("scene-options", "render-settings", "status"):
        with state_lock(state):
            pass  # Recover an interrupted settings write before reading either file.
    if action == "install-tool":
        from core import installer
        if (len(sys.argv) not in (3, 4) or sys.argv[2] not in installer.PACKAGES
                or sys.argv[3:] not in ([], ["--confirm"])):
            raise ValueError("Invalid installer arguments")
        tool = sys.argv[2]
        settings = load_settings(config)
        try:
            if len(sys.argv) == 3:
                print(json.dumps(installer.plan(tool, settings)))
            else:
                print(json.dumps({"installed": installer.confirmed_install(tool, settings)}))
        except installer.InstallError as error:
            print(json.dumps({"error": str(error)}))
            return ExitCode.FAILURE
        return ExitCode.SUCCESS
    if action == "setup":
        from core.setup import setup
        print(json.dumps(setup(state, config, sys.argv[2:])))
        return ExitCode.SUCCESS
    if action == "monitor-layout" and len(sys.argv) == 2:
        from core.wallpaper.monitor_layout import settings
        print(json.dumps(settings(backend.Wallpaper(load_settings(config)))))
        return ExitCode.SUCCESS
    if action == "monitor-layout-apply" and len(sys.argv) == 3:
        from core.wallpaper.monitor_layout import apply
        return apply(backend.Wallpaper(load_settings(config)), json.loads(sys.argv[2]))
    if action == "scene-properties" and len(sys.argv) in (3, 4):
        from core.wallpaper import scene_properties
        player = backend.Wallpaper(load_settings(config))
        if len(sys.argv) == 4:
            scene_properties.update(player, sys.argv[2], json.loads(sys.argv[3]))
        else:
            print(json.dumps(scene_properties.inspect(player, sys.argv[2])))
        return ExitCode.SUCCESS
    if action == "theme-bindings":
        from core.wallpaper.theme_bindings import update
        print(json.dumps(update(state, sys.argv[2:])))
        return ExitCode.SUCCESS
    if action == "theme-tick":
        from core.wallpaper.theme_bindings import tick
        return tick(backend.Wallpaper(load_settings(config)))
    if action == "schedule":
        from core.wallpaper.schedule import settings
        print(json.dumps(settings(state, sys.argv[2:])))
        return ExitCode.SUCCESS
    if action == "schedule-tick":
        from core.wallpaper.schedule import tick
        return tick(backend.Wallpaper(load_settings(config)))
    if action == "playlist":
        from core.wallpaper.playlist import settings
        print(json.dumps(settings(state, sys.argv[2:])))
        return ExitCode.SUCCESS
    if action == "playlist-tick":
        from core.wallpaper.playlist import tick
        return tick(backend.Wallpaper(load_settings(config)))
    if action == "collections":
        from core.wallpaper import collections
        print(json.dumps(collections.update(state, sys.argv[2:])))
        return ExitCode.SUCCESS
    if action == "favorites":
        from core.wallpaper.state import read_favorites, save_state
        path = state / "favorites.json"
        state.mkdir(parents=True, exist_ok=True)
        with lock_file(state / "favorites.lock") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            favorites = read_favorites(path)
            if len(sys.argv) > 2:
                if len(sys.argv) != 4 or sys.argv[2] not in {"add", "remove"} or not WALLPAPER_ID.fullmatch(sys.argv[3]):
                    raise ValueError("Invalid favorite action")
                item_id = sys.argv[3]
                if sys.argv[2] == "add" and item_id not in favorites:
                    favorites.append(item_id)
                elif sys.argv[2] == "remove":
                    favorites = [item for item in favorites if item != item_id]
                save_state(path, favorites)
            print(json.dumps(favorites))
        return ExitCode.SUCCESS
    if action == "scene-options":
        from core.wallpaper.options import load, save
        path = state / "scene-options.json"
        if len(sys.argv) > 2:
            with state_lock(state):
                options = save(path, json.loads(sys.argv[2]))
        else:
            options = load(path)
        print(json.dumps(options))
        return ExitCode.SUCCESS
    if action == "thumbnail" and len(sys.argv) == 3:
        from core.steam.thumbnail import fetch
        print(fetch(sys.argv[2]))
        return ExitCode.SUCCESS
    if action == "scroll-speed":
        from core.wallpaper.state import read_state, save_state
        path = state / "scroll-speed.json"
        if len(sys.argv) not in (2, 4):
            raise ValueError("Invalid scroll settings")
        values = read_state(path) if len(sys.argv) == 2 else {"mouse": sys.argv[2], "touchpad": sys.argv[3]}
        allowed = {"0.5", "0.75", "1", "1.5", "2", "3"}
        if not isinstance(values, dict):
            raise ValueError("Invalid scroll settings")
        values = {key: values.get(key, "1") for key in ("mouse", "touchpad")}
        if any(value not in allowed for value in values.values()):
            raise ValueError("Invalid scroll settings")
        if len(sys.argv) == 4:
            state.mkdir(parents=True, exist_ok=True)
            save_state(path, values)
        print(json.dumps(values))
        return ExitCode.SUCCESS
    if action in {"preview-mode", "language", "ui-scale"}:
        from core.wallpaper.state import read_state, save_state
        path = state / (action + ".json")
        choices = {
            "language": ("system", "en", "ru"),
            "preview-mode": ("always", "hover", "off"),
            "ui-scale": ("100", "80", "90", "110", "125"),
        }[action]
        if len(sys.argv) > 3:
            raise ValueError("Too many preference arguments")
        settings = read_state(path) if len(sys.argv) == 2 else {"mode": sys.argv[2]}
        mode = settings.get("mode", choices[0]) if isinstance(settings, dict) else None
        if mode not in choices:
            raise ValueError("Invalid preference")
        if len(sys.argv) == 3:
            state.mkdir(parents=True, exist_ok=True)
            save_state(path, {"mode": mode})
        print(mode)
        return ExitCode.SUCCESS
    if action == "wallpaper-settings" and len(sys.argv) in (4, 5):
        render_settings.update(state, sys.argv[2], sys.argv[3:])
        return ExitCode.SUCCESS
    if action == "save-playback" and len(sys.argv) == 3:
        render_settings.save_playback(state, json.loads(sys.argv[2]))
        return ExitCode.SUCCESS
    if action == "render-settings" and sys.argv[2:] == ["--profile"]:
        with state_lock(state):
            print(json.dumps(render_settings.snapshot(state)))
        return ExitCode.SUCCESS
    if action == "render-settings":
        from core.wallpaper.state import read_state, save_state
        path = state / "render-settings.json"
        if len(sys.argv) > 2:
            if len(sys.argv) != 4:
                raise ValueError("Expected FPS and quality")
            settings = render_settings.parse(*sys.argv[2:4])
            state.mkdir(parents=True, exist_ok=True)
            with state_lock(state):
                save_state(path, {**read_state(path), **settings})
        settings = read_state(path)
        result = {"fps": settings.get("fps", 30), "quality": settings.get("quality", "full"),
                  "configured": path.exists()}
        if "beforeProfile" in settings:
            result["before"] = settings["beforeProfile"]
        print(json.dumps(result))
        return ExitCode.SUCCESS
    if action == "fullscreen-sync":
        from core.wallpaper.fullscreen import sync
        player = backend.Wallpaper(load_settings(config))
        if player.unit:
            sync(player)
        return ExitCode.SUCCESS
    if action == "benchmark":
        from core.wallpaper.benchmark import measure
        print(json.dumps(measure(backend.Wallpaper(load_settings(config)))))
        return ExitCode.SUCCESS
    if action == "benchmark-compare" and len(sys.argv) == 4:
        from core.wallpaper.comparison import run
        print(json.dumps(run(backend.Wallpaper(load_settings(config)), sys.argv[2], sys.argv[3])))
        return ExitCode.SUCCESS
    if action == "benchmark-tune":
        from core.wallpaper.benchmark import tune
        if len(sys.argv) not in (4, 5):
            raise ValueError("Invalid benchmark settings")
        return tune(backend.Wallpaper(load_settings(config)), sys.argv[2], sys.argv[3:])
    if action == "resources":
        from core.wallpaper.resources import sample
        print(json.dumps(sample()))
        return ExitCode.SUCCESS
    if action == "scene-storage":
        from core.wallpaper.exports import storage
        if len(sys.argv) == 2:
            info = storage(state)
        elif len(sys.argv) == 4 and sys.argv[2] == "clean":
            info = storage(state, sys.argv[3])
        else:
            raise ValueError("Invalid scene storage action")
        print(json.dumps(info))
        return ExitCode.SUCCESS
    if action == "video-cache":
        from core.wallpaper.cache import cache_info, clean_cache, set_cache_limit
        command = sys.argv[2] if len(sys.argv) > 2 else "info"
        if command == "limit" and len(sys.argv) == 4:
            info = set_cache_limit(state, sys.argv[3])
        elif command in {"info", "clean"} and len(sys.argv) <= 3:
            info = clean_cache(state) if command == "clean" else cache_info(state)
        else:
            raise ValueError("Invalid video cache action")
        print(json.dumps(info))
        return ExitCode.SUCCESS
    if action == "dependencies":
        from core.diagnostics import check_tools, missing
        if sys.argv[2:] == ["--json"]:
            print(json.dumps(check_tools(load_settings(config))))
        else:
            for program in missing(*(("python", "curl", "inotifywait") if legacy() else ("curl",))):
                print(program)
        return ExitCode.SUCCESS
    if (action == "optimize" and len(sys.argv) == 3) or (action == "record-scene" and len(sys.argv) in (3, 7)):
        from core.wallpaper.optimize import NoVideo, optimize
        key = sys.argv[2]
        if not library.ITEM_ID.fullmatch(key):
            raise ValueError("Invalid Workshop ID")
        rows = library.items(library.steam_apps(load_settings(config)), key)
        if not rows or rows[0]["kind"] != "scene":
            return ExitCode.UNSUPPORTED
        if action == "record-scene":
            from core.wallpaper.optimize import recording_tools, record_scene, scene_method
            tools = recording_tools(backend.Wallpaper(load_settings(config)))
            if not tools or not scene_method(rows[0]):
                return ExitCode.UNSUPPORTED
            import signal
            def cancel_capture(signum, frame):
                raise SystemExit(ExitCode.CANCELLED)
            signal.signal(signal.SIGTERM, cancel_capture)
            print(record_scene(state, rows[0], tools, *sys.argv[3:]))
            return ExitCode.SUCCESS
        try:
            print(optimize(state, rows[0]))
        except NoVideo:
            return ExitCode.UNSUPPORTED
        return ExitCode.SUCCESS
    if (action == "trim-video" and len(sys.argv) in (5, 6)) or (action == "trim-strip" and len(sys.argv) == 3):
        from core.wallpaper.trim import edit
        print(edit(state, sys.argv[2], sys.argv[3:]))
        return ExitCode.SUCCESS
    if action == "rename" and len(sys.argv) == 4:
        from core.wallpaper.state import read_state, save_state
        key, name = sys.argv[2], sys.argv[3].strip()
        if not WALLPAPER_ID.fullmatch(key) or len(name) > 120 or any(ord(c) < 32 for c in name):
            raise ValueError("Invalid wallpaper name or ID")
        state.mkdir(parents=True, exist_ok=True)
        with lock_file(state / "names.lock") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            path = state / "names.json"
            names = read_state(path)
            if name:
                names[key] = name
            else:
                names.pop(key, None)
            save_state(path, names)
        return ExitCode.SUCCESS
    if action == "list":
        from core.wallpaper.trim import recording
        rows = library.items(library.steam_apps(load_settings(config)))
        from core.wallpaper.optimize import annotate_scenes
        annotate_scenes(rows, backend.Wallpaper(load_settings(config)))
        for item in local.items(state):
            if recording(state, item):
                item["recordingUrl"] = Path(item["file"]).as_uri()
            item["file"] = item.pop("previewFile")
            rows.append(item)
        from core.wallpaper.state import read_state
        names = read_state(state / "names.json")
        presets = render_settings.overrides(state)
        for row in rows:
            if row["workshopId"] in presets:
                row["renderSettings"] = presets[row["workshopId"]]
            name = names.get(row["workshopId"])
            if name:
                row["originalTitle"] = row["title"]
                row["title"] = name
        print(json.dumps(rows))
        return ExitCode.SUCCESS
    if action in {"import-video", "remove-video"} and len(sys.argv) == 3:
        if action == "import-video":
            print(local.import_video(state, sys.argv[2]))
        else:
            local.remove_video(state, sys.argv[2])
        return ExitCode.SUCCESS
    if action == "catalog":
        catalog.main(sys.argv[2:9])
        return ExitCode.SUCCESS
    if action == "steam-session":
        userfile = state / "steam-user"
        try:
            if userfile.stat().st_size:
                print(userfile.stat().st_mtime_ns)
        except FileNotFoundError:
            pass
        return ExitCode.SUCCESS
    if action == "remove-workshop" and len(sys.argv) in (3, 4):
        from core.steam.removal import remove
        print(json.dumps(remove(backend.Wallpaper(load_settings(config)), *sys.argv[2:])))
        return ExitCode.SUCCESS
    if action == "download-queue":
        from core.steam.queue import update
        print(json.dumps(update(state, sys.argv[2:])))
        return ExitCode.SUCCESS
    if action == "download-queued" and len(sys.argv) == 3:
        return steam_download.download(str(config), sys.argv[2], queued=True)
    if action == "download":
        return steam_download.download(str(config), sys.argv[2] if len(sys.argv) > 2 else "")
    if action == "steam-signin":
        return steam_signin.signin(str(config))
    if action in {"status", "apply", "toggle"} or action in backend.FAVORITE_ACTIONS:
        return backend.Wallpaper(load_settings(config)).run(action, sys.argv[2] if len(sys.argv) > 2 else "")
    return ExitCode.UNSUPPORTED


def run():
    try:
        sys.exit(main())
    except UnsupportedRendererOptions:
        sys.exit(ExitCode.RENDERER_OPTIONS_UNSUPPORTED)
    except backend.MissingRenderer:
        sys.exit(ExitCode.RENDERER_MISSING)
    except CacheBusy:
        sys.exit(ExitCode.BUSY)
    except ConversionCancelled:
        sys.exit(ExitCode.CANCELLED)
    except (TimeoutError, subprocess.TimeoutExpired):
        sys.exit(ExitCode.CONVERSION_TIMEOUT)
    except ConfigError as error:
        print(f"Configuration error: {error}", file=sys.stderr)
        sys.exit(ExitCode.INVALID_CONFIG)
    except WallpaperMissing as error:
        print(f"Wallpaper missing: {error}", file=sys.stderr)
        sys.exit(ExitCode.WALLPAPER_MISSING)
    except PlaybackFailed as error:
        print(f"Playback failed: {error}", file=sys.stderr)
        sys.exit(ExitCode.PLAYBACK_FAILED)
    except BackgroundDisabled as error:
        print(str(error), file=sys.stderr)
        sys.exit(ExitCode.BACKGROUND_DISABLED)
    except DesktopUnavailable as error:
        print(f"Omarchy unavailable: {error}", file=sys.stderr)
        sys.exit(ExitCode.OMARCHY_UNAVAILABLE)
    except (OSError, UnicodeError, ValueError, RuntimeError, KeyError, EOFError, subprocess.SubprocessError) as error:
        print(f"Plugin error: {error}", file=sys.stderr)
        sys.exit(ExitCode.FAILURE)
