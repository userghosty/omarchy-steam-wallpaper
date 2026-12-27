"""Own only the media and scene services of this Hyprland session."""

import fcntl
import hashlib
import json
import os
import re
import subprocess
from contextlib import contextmanager
from pathlib import Path

from core.files import lock_file
from core.wallpaper.state import CacheBusy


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
    @staticmethod
    def monitor_names():
        return outputs()

    def __init__(self):
        session = os.environ["HYPRLAND_INSTANCE_SIGNATURE"]
        self.session = hashlib.sha256(session.encode()).hexdigest()[:16]
        self.unit = f"linux-live-wallpaper-scene-{self.session}.service"
        self.media = f"linux-live-wallpaper-media-{self.session}.service"

    def check_owner(self, state):
        previous = state.get("session")
        if not previous or previous == self.session:
            return
        if not isinstance(previous, str) or not re.fullmatch("[a-f0-9]{16}", previous):
            raise ValueError("Invalid playback session")
        if any(active(f"linux-live-wallpaper-{kind}-{previous}.service") for kind in ("media", "scene")):
            raise RuntimeError("Wallpaper is active in another Hyprland session")

    def media_active(self):
        return active(self.media)

    def current(self, player):
        if player.background.is_symlink() and self.media_active():
            return str(player.background.resolve())
        return "@scene" if player.scene_active() else ""

    def static_background(self, player, current):
        # Releasing our layer exposes the user's existing background.
        return ""

    def scene_target(self, player, current):
        return "@scene"

    def stop_media(self, player):
        if self.media_active():
            subprocess.run(["systemctl", "--user", "stop", self.media], check=True, timeout=10)
        if player.background.is_symlink():
            player.background.unlink()
        elif player.background.exists():
            raise ValueError("Expected a wallpaper link")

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


def peer_active(omarchy, desktop):
    """Check only the other profile's renderer, never an arbitrary user wallpaper."""
    from core.constants import SCENE_UNIT
    from core.wallpaper.state import read_state

    base = Path(os.environ.get("XDG_STATE_HOME") or Path.home() / ".local/state")
    if omarchy:
        return (base / "linux-live-wallpaper").is_dir() and (
            desktop.media_active() or active(desktop.unit))
    folder = base / "omarchy/kaba4ok.live-wallpaper"
    if not folder.is_dir():
        return False
    current = Path.home() / ".local/state/omarchy/current/background"
    playback = read_state(folder / "playback.json")
    if current.exists():
        target = str(current.resolve())
        if playback.get("kind") == "video" and playback.get("target") == target:
            return True
        marker = read_state(folder / "fullscreen.json")
        if marker.get("mode") == "game" and marker.get("poster") == target:
            return True
    return active(SCENE_UNIT)

@contextmanager
def renderer_access(omarchy):
    """Share a profile's existing lock policy but exclude competing desktop adapters."""
    runtime = os.environ.get("XDG_RUNTIME_DIR")
    if not runtime or not os.getenv("HYPRLAND_INSTANCE_SIGNATURE") or not os.getenv("WAYLAND_DISPLAY"):
        yield
        return
    desktop = Hyprland()
    prefix = Path(runtime) / ("linux-live-wallpaper-" + desktop.session)
    own, peer = ("omarchy", "standalone") if omarchy else ("standalone", "omarchy")
    with lock_file(prefix.with_suffix("." + own)) as lease:
        try:
            fcntl.flock(lease, fcntl.LOCK_SH | fcntl.LOCK_NB)
            with lock_file(prefix.with_suffix("." + peer)) as probe:
                fcntl.flock(probe, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError as error:
            raise CacheBusy() from error
        if peer_active(omarchy, desktop):
            raise CacheBusy()
        yield
