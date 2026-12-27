"""Desktop selection and Omarchy background operations."""

import os
import shutil
import subprocess
import time
from pathlib import Path

from core.constants import SCENE_UNIT


def detect():
    if not os.getenv("HYPRLAND_INSTANCE_SIGNATURE") or not os.getenv("WAYLAND_DISPLAY"):
        return "offline"
    if shutil.which("omarchy") and (Path.home() / ".local/state/omarchy/current").is_dir():
        return "omarchy"
    return "hyprland"


def profile():
    # Direct plugin.py invocations retain the original plugin contract.
    name = os.getenv("LWM_DESKTOP", "omarchy")
    if name not in ("omarchy", "hyprland", "offline"):
        raise ValueError("Invalid LWM_DESKTOP")
    return name


def legacy():
    return profile() == "omarchy"


def notification():
    return "omarchy-notification-send" if legacy() else "notify-send"


class Omarchy:
    unit = SCENE_UNIT

    def current(self, player):
        return str(player.background.resolve()) if player.background.exists() else ""

    def set_background(self, player, path):
        target = str(Path(path).resolve(strict=True))
        if player.current() == target:
            return
        subprocess.run(["omarchy", "theme", "bg", "set", target], check=True, timeout=12)
        for _ in range(50):
            if player.current() == target:
                return
            time.sleep(0.1)
        raise RuntimeError("Background did not change")

    def scene_target(self, player, current):
        return player.static_background(current)

    def static_background(self, player, current):
        def image(path):
            return bool(path) and Path(path).suffix.lower() in {".jpg", ".jpeg", ".png", ".webp"} and Path(path).is_file()
        if image(current):
            return current
        fallback = player.settings.get("fallback", "")
        if isinstance(fallback, str) and Path(fallback).is_absolute() and image(fallback):
            return fallback
        backgrounds = player.background.parent / "theme/backgrounds"
        for path in sorted(backgrounds.glob("*")):
            if image(str(path)):
                return str(path)
        raise RuntimeError("No static background available")


class Offline:
    @staticmethod
    def monitor_names():
        return []

    unit = None

    def current(self, player):
        return ""

    def static_background(self, player, current):
        raise RuntimeError("Playback requires a Hyprland session")


def adapter():
    if legacy():
        return Omarchy()
    if profile() == "hyprland" and os.getenv("HYPRLAND_INSTANCE_SIGNATURE") and os.getenv("WAYLAND_DISPLAY"):
        from core.hyprland import Hyprland
        return Hyprland()
    return Offline()
