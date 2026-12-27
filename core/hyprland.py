"""Own only the media and scene services of this Hyprland session."""

import hashlib
import json
import os
import subprocess
from pathlib import Path


def outputs():
    monitors = json.loads(subprocess.check_output(["hyprctl", "-j", "monitors"], timeout=3))
    names = [m["name"] for m in monitors if not m.get("disabled") and m.get("mirrorOf", "none") in ("none", "")]
    if not names or not all(isinstance(name, str) and name for name in names):
        raise RuntimeError("No monitors found")
    return names


def active(unit):
    result = subprocess.run(["systemctl", "--user", "is-active", "--quiet", unit], timeout=4)
    if result.returncode not in (0, 3, 4):
        raise RuntimeError("Cannot query the user service manager")
    return result.returncode == 0


class Hyprland:
    def __init__(self):
        session = os.environ["HYPRLAND_INSTANCE_SIGNATURE"]
        self.session = hashlib.sha256(session.encode()).hexdigest()[:16]
        self.unit = f"linux-live-wallpaper-scene-{self.session}.service"
        self.media = f"linux-live-wallpaper-media-{self.session}.service"

    def current(self, player):
        if player.background.is_symlink() and active(self.media):
            return str(player.background.resolve())
        return "@scene" if player.scene_active() else ""

    def static_background(self, player, current):
        # Releasing our layer exposes the user's existing background.
        return ""

    def scene_target(self, player, current):
        return "@scene"

    def stop_media(self, player):
        if active(self.media):
            subprocess.run(["systemctl", "--user", "stop", self.media], check=True, timeout=10)
        player.background.unlink(missing_ok=True)

    def set_background(self, player, path):
        if not path or path == "@scene":
            self.stop_media(player)
            return
        target = Path(path).resolve(strict=True)
        if not target.is_file():
            raise ValueError("Expected a media file")
        outputs()
        self.stop_media(player)
        still = target.suffix.lower() in {".png", ".jpg", ".jpeg", ".webp"}
        shell = Path(__file__).resolve().parents[1] / "wallpaper.qml"
        command = [
            "systemd-run", "--user", "--quiet", "--collect", "--unit", self.media,
            "--property=Type=notify", "--property=NotifyAccess=all", "--property=TimeoutStartSec=12",
            "--setenv=WAYLAND_DISPLAY", "--setenv=HYPRLAND_INSTANCE_SIGNATURE",
            "--setenv=LWM_SOURCE=" + target.as_uri(), "--setenv=LWM_STILL=" + str(int(still)),
            "qs", "-p", str(shell),
        ]
        try:
            subprocess.run(command, timeout=18, check=True)
            if not active(self.media):
                raise RuntimeError("Wallpaper stopped during startup")
            player.background.symlink_to(target)
        except Exception:
            self.stop_media(player)
            raise

    def pause(self, value):
        pid = subprocess.check_output(["systemctl", "--user", "show", self.media,
                                       "-p", "MainPID", "--value"], timeout=3, text=True).strip()
        if not pid.isdigit() or int(pid) <= 0:
            raise RuntimeError("No video process")
        subprocess.run(["qs", "ipc", "--pid", pid, "call", "video", "pause", str(value).lower()],
                       timeout=4, check=True)
