"""Python helpers for the wallpaper widget's gradual migration."""

import json
import fcntl
import os
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

from core.steam import library
from core.config import load_settings


def find_tool(settings, key, executable):
    configured = settings.get(key) or ""
    if not isinstance(configured, str):
        raise ValueError(f"Invalid {key} path")
    if configured:
        path = Path(configured)
        return str(path) if path.is_absolute() and path.is_file() and os.access(path, os.X_OK) else None
    found = shutil.which(executable)
    if found:
        return found
    if key == "renderer":
        path = Path.home() / ".local/opt/steam-workshop-renderer/linux-wallpaperengine"
        if path.is_file() and os.access(path, os.X_OK):
            return str(path)
    return None


class Wallpaper:
    unit = "kaba4ok-steam-wallpaper.service"
    startup_timeout = 80
    startup_interval = 0.15
    startup_stable_polls = 4

    def __init__(self, settings):
        self.settings = settings
        self.state = Path(os.environ.get("XDG_STATE_HOME", Path.home() / ".local/state")) / "omarchy/kaba4ok.live-wallpaper"
        self.background = Path.home() / ".local/state/omarchy/current/background"
        self.playback = self.state / "playback.json"

    def current(self):
        return str(self.background.resolve()) if self.background.exists() else ""

    def read_playback(self):
        try:
            return json.loads(self.playback.read_text())
        except FileNotFoundError:
            return {}

    def scene_active(self):
        return subprocess.run(["systemctl", "--user", "is-active", "--quiet", self.unit]).returncode == 0

    def active(self):
        state = self.read_playback()
        if state.get("target") != self.current() or not state.get("target"):
            return ""
        if state.get("kind") == "scene" and not self.scene_active():
            return ""
        return state.get("id", "")

    def stop_scene(self):
        if self.scene_active():
            subprocess.run(["systemctl", "--user", "stop", self.unit], check=True)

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
        found = library.items(library.steam_apps(self.settings), item_id)
        if not found:
            raise RuntimeError("Wallpaper not found")
        return found[0]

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
            subprocess.run(cmd, check=True)
            try:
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

    def restore_previous(self, current, previous_id, previous_kind):
        self.set_background(current)
        if previous_kind == "scene":
            item = self.item(previous_id)
            renderer, assets = self.scene_tools()
            self.start_scene(item["dir"], renderer, assets)

    def apply(self, item_id):
        if not library.ITEM_ID.fullmatch(item_id):
            return 1
        item = self.item(item_id)
        kind = item["kind"]
        if kind not in {"scene", "video"}:
            return 2
        current = self.current()
        previous_id = self.active()
        old = self.read_playback() if previous_id else {}
        restore = old.get("restore", current)
        if not Path(restore).is_file():
            restore = self.static_background(current)
        if kind == "scene":
            renderer, assets = self.scene_tools()
            target = self.static_background(current)
        else:
            target = item["file"]
        self.state.mkdir(parents=True, exist_ok=True)
        self.stop_scene()
        try:
            if kind == "scene":
                self.start_scene(item["dir"], renderer, assets)
            self.set_background(target)
            state = {"id": item_id, "kind": kind, "target": self.current(), "restore": restore}
            fd, pending = tempfile.mkstemp(prefix="playback.", dir=self.state)
            try:
                with os.fdopen(fd, "w") as file:
                    json.dump(state, file)
                os.replace(pending, self.playback)
            finally:
                if os.path.exists(pending):
                    os.unlink(pending)
        except Exception:
            self.stop_scene()
            try:
                self.restore_previous(current, previous_id, old.get("kind", ""))
            except Exception as error:
                print(f"Could not restore previous wallpaper: {error}", file=sys.stderr)
            raise
        return 0

    def toggle(self):
        item_id = self.active()
        state = self.read_playback()
        if not item_id:
            return self.apply(state["id"]) if state.get("id") else 7
        current = self.current()
        restore = state.get("restore", "")
        if not Path(restore).is_file():
            restore = self.static_background(current)
        self.stop_scene()
        try:
            self.set_background(restore)
        except Exception:
            try:
                self.restore_previous(current, item_id, state.get("kind", ""))
            except Exception as error:
                print(f"Could not restore previous wallpaper: {error}", file=sys.stderr)
            raise
        return 0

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
            print(self.active(), end="")
            return 0
        self.state.mkdir(parents=True, exist_ok=True)
        with (self.state / "lock").open("w") as lock:
            try:
                fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError:
                return 1
            return self.apply(item_id) if action == "apply" else self.toggle()


class MissingRenderer(Exception):
    pass


def main():
    action = sys.argv[1]
    if action == "dependencies":
        for program in ("python", "jq", "curl", "inotifywait"):
            if not shutil.which(program):
                print(program)
        return 0
    if action == "find-tool":
        path = find_tool(load_settings(sys.argv[2]), sys.argv[3], sys.argv[4])
        if not path:
            return 1
        print(path)
        return 0
    if action in {"status", "apply", "toggle"}:
        return Wallpaper(load_settings(sys.argv[2])).run(action, sys.argv[3] if len(sys.argv) > 3 else "")
    return 2


if __name__ == "__main__":
    try:
        sys.exit(main())
    except MissingRenderer:
        sys.exit(6)
    except (OSError, UnicodeError, ValueError, RuntimeError, KeyError, subprocess.SubprocessError) as error:
        print(f"Wallpaper error: {error}", file=sys.stderr)
        sys.exit(1)
