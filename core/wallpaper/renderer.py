"""Manage the external scene renderer and its readiness checks."""

import json
import os
import subprocess
import tempfile
import time
from pathlib import Path

from core.paths import find_tool
from core.constants import SCENE_UNIT
from core.steam import library


class MissingRenderer(Exception):
    pass


class SceneRenderer:
    unit = SCENE_UNIT
    startup_timeout = 80
    startup_interval = 0.15
    startup_stable_polls = 4

    def scene_active(self):
        return subprocess.run(["systemctl", "--user", "is-active", "--quiet", self.unit]).returncode == 0

    def stop_scene(self):
        if self.scene_active():
            subprocess.run(["systemctl", "--user", "stop", self.unit], check=True)

    def scene_tools(self):
        renderer = find_tool(self.settings, "renderer", "linux-wallpaperengine")
        assets = self.settings.get("assets") or ""
        if not assets:
            for app in library.steam_apps(self.settings):
                candidate = app / "common/wallpaper_engine/assets"
                if candidate.is_dir():
                    assets = str(candidate)
                    break
        if not renderer or not isinstance(assets, str) or not Path(assets).is_absolute() or not Path(assets).is_dir():
            raise MissingRenderer()
        return renderer, assets

    def start_scene(self, path, renderer, assets):
        monitors = json.loads(subprocess.check_output(["hyprctl", "-j", "monitors"]))
        if not monitors:
            raise RuntimeError("No monitors found")
        with tempfile.TemporaryDirectory(prefix="steam-wallpaper-ready.", dir=os.environ.get("XDG_RUNTIME_DIR", "/tmp")) as trial:
            frame = str(Path(trial) / "frame.png")
            cmd = ["systemd-run", "--user", "--quiet", "--collect", "--unit", self.unit, "--property=Type=exec",
                   "--setenv=WAYLAND_DISPLAY=" + os.environ["WAYLAND_DISPLAY"],
                   "--setenv=HYPRLAND_INSTANCE_SIGNATURE=" + os.environ["HYPRLAND_INSTANCE_SIGNATURE"],
                   renderer, "--assets-dir", assets, "--layer", "bottom", "--fps", "30", "--fps-battery", "15",
                   "--silent", "--disable-mouse", "--screenshot", frame]
            for monitor in monitors:
                cmd.extend(["--screen-root", monitor["name"], "--bg", path, "--scaling", "fill", "--render-scale", "0.75"])
            try:
                subprocess.run(cmd, check=True)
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
                        return
                    time.sleep(self.startup_interval)
                raise RuntimeError("Renderer startup timed out")
            except Exception:
                self.stop_scene()
                raise

