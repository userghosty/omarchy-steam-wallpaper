"""Manage the external scene renderer and its readiness checks."""

import json
import os
import re
import subprocess
import tempfile
import time
from pathlib import Path

from core.paths import find_tool, state_dir
from core.wallpaper.state import read_state
from core.wallpaper.options import load as load_scene_options, arguments as scene_arguments, validate as validate_options
from core.constants import SCENE_UNIT
from core.steam import library


class MissingRenderer(Exception):
    pass


class UnsupportedRendererOptions(Exception):
    pass


class SceneRenderer:
    unit = SCENE_UNIT
    startup_timeout = 80
    startup_interval = 0.15
    startup_stable_polls = 4

    def scene_active(self):
        return subprocess.run(["systemctl", "--user", "is-active", "--quiet", self.unit], timeout=3).returncode == 0

    def stop_scene(self):
        if self.scene_active():
            subprocess.run(["systemctl", "--user", "stop", self.unit], check=True, timeout=15)

    def scene_paths(self):
        renderer = find_tool(self.settings, "renderer", "linux-wallpaperengine")
        assets = self.settings.get("assets") or ""
        if not assets:
            for app in library.steam_apps(self.settings):
                candidate = app / "common/wallpaper_engine/assets"
                if candidate.is_dir():
                    assets = str(candidate)
                    break
        if not isinstance(assets, str) or not Path(assets).is_absolute() or not Path(assets).is_dir():
            assets = None
        return renderer, assets

    def scene_tools(self):
        renderer, assets = self.scene_paths()
        if not renderer or not assets:
            raise MissingRenderer()
        return renderer, assets

    def scene_config(self, value=None):
        if value is None:
            settings = read_state(state_dir() / "render-settings.json")
            value = {
                "fps": settings.get("fps", 30),
                "quality": settings.get("quality", "full"),
                "options": load_scene_options(state_dir() / "scene-options.json"),
            }
        if not isinstance(value, dict):
            raise ValueError("Invalid rendering settings")
        fps = value.get("fps", 30)
        quality = value.get("quality", "full")
        if fps not in (15, 30, 60, 120) or quality not in ("full", "half", "quarter"):
            raise ValueError("Invalid rendering settings")
        from core.wallpaper.scene_properties import validate
        result = {"fps": fps, "quality": quality, "options": validate_options(value.get("options", {}))}
        properties = validate(value.get("properties", {}))
        if properties:
            result["properties"] = properties
        if "layout" in value:
            from core.wallpaper.monitor_layout import validate as validate_layout
            result["layout"] = validate_layout(value["layout"])
        return result

    def validate_scene_options(self, renderer, config=None):
        config = self.scene_config(config)
        quality = config["quality"]
        options = config["options"]
        requested = [arg for arg in scene_arguments(options) if arg.startswith("--")]
        if options["battery"] == "pause":
            requested.remove("--pause-on-battery")
            requested.append("--control-file")
        if quality != "full":
            requested.append("--resolution")
        if config.get("layout"):
            requested.extend(["--screen-root", "--bg"])
        if config.get("properties"):
            requested.append("--set-property")
        if not requested:
            return
        try:
            result = subprocess.run([renderer, "--help"], capture_output=True, text=True, timeout=10)
        except (OSError, subprocess.SubprocessError) as error:
            raise UnsupportedRendererOptions() from error
        supported = set(re.findall(r"(?<![\w-])--[a-z][a-z0-9-]*", result.stdout + result.stderr))
        if result.returncode or any(flag not in supported for flag in requested):
            raise UnsupportedRendererOptions()

    def start_scene(self, path, renderer, assets, config=None):
        config = self.scene_config(config)
        fps = config["fps"]
        quality = config["quality"]
        monitors = json.loads(subprocess.check_output(["hyprctl", "-j", "monitors"], timeout=3))
        if not monitors:
            raise RuntimeError("No monitors found")
        with tempfile.TemporaryDirectory(prefix="steam-wallpaper-ready.", dir=os.environ.get("XDG_RUNTIME_DIR", "/tmp")) as trial:
            frame = str(Path(trial) / "frame.png")
            cmd = ["systemd-run", "--user", "--quiet", "--collect", "--unit", self.unit, "--property=Type=exec",
                   "--setenv=WAYLAND_DISPLAY=" + os.environ["WAYLAND_DISPLAY"],
                   "--setenv=HYPRLAND_INSTANCE_SIGNATURE=" + os.environ["HYPRLAND_INSTANCE_SIGNATURE"],
                   renderer, "--assets-dir", assets, "--layer", "bottom", "--fps", str(fps),
                   "--silent", "--disable-mouse", "--screenshot", frame]
            options = config["options"]
            extra_args = scene_arguments(options)
            battery_pause = options["battery"] == "pause"
            if battery_pause:
                # Pause only after the first frame: otherwise startup readiness
                # cannot be checked when the laptop already runs on battery.
                extra_args.remove("--pause-on-battery")
                control_file = state_dir() / "renderer-control"
                control_file.parent.mkdir(parents=True, exist_ok=True)
                control_file.write_text("fps-battery=off\n", encoding="utf-8")
                cmd.extend(["--control-file", str(control_file)])
            cmd.extend(extra_args)
            for key, value in config.get("properties", {}).items():
                cmd.extend(["--set-property", key + "=" + value])
            if quality != "full":
                cmd.extend(["--resolution", quality])
            from core.wallpaper.monitor_layout import resolve
            paths = resolve(self, config.get("layout", {}))
            for monitor in monitors:
                name = monitor["name"]
                if not monitor.get("disabled"):
                    cmd.extend(["--screen-root", name, "--bg", paths.get(name, path), "--scaling", "fill"])
            if config.get("layout"):
                cmd.append(path)  # Default for newly connected outputs.
            try:
                subprocess.run(cmd, check=True, timeout=15)
                stable_polls = 0
                for _ in range(self.startup_timeout):
                    if Path(frame).is_file() and Path(frame).stat().st_size:
                        stable_polls += 1
                    else:
                        stable_polls = 0
                    if not self.scene_active():
                        if stable_polls:
                            raise RuntimeError("Renderer stopped after creating a frame")
                        raise RuntimeError("Renderer stopped before starting")
                    # A single frame only proves that rendering began. Require the
                    # service to stay active for several consecutive polls, since
                    # it can still exit immediately after writing the frame.
                    if stable_polls >= self.startup_stable_polls:
                        if config["options"]["fullscreen"] == "game":
                            destination = state_dir() / "scene-frame.png"
                            destination.write_bytes(Path(frame).read_bytes())
                        if battery_pause:
                            control_file.write_text("fps-battery=0\n", encoding="utf-8")
                            subprocess.run(["systemctl", "--user", "kill", "--kill-whom=main", "--signal=USR1", self.unit], check=True, timeout=3)
                        return
                    time.sleep(self.startup_interval)
                raise RuntimeError("Renderer startup timed out")
            except Exception:
                self.stop_scene()
                raise

