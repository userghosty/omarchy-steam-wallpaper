"""In-memory desktop state for playback tests."""

import copy
from pathlib import Path

from core.wallpaper.desktop import DesktopUnavailable, OmarchyUnavailable, VIDEO_SUFFIXES


class FakeDesktop:
    def __init__(self, monitors=("DP-1",)):
        self.shell_ok = True
        self.background_enabled = True
        self.monitors = list(monitors)
        self.hypr_available = True
        self.owe_available = True
        self.suspended = False
        self.calls = []
        self.events = []
        self.suspended_calls = []
        self.owe_refresh_calls = 0
        self.on_refresh = None

        self.engine = "shell"
        self.source_path = ""
        self.source_kind = "still"
        self.loaded_path = ""
        self.loaded_kind = ""
        self.media_ready = True
        self.render_alive = True
        self.job_running = False
        self.paused = False
        self.manual_pause = False
        self.idle_pause = False
        self.intro = False

        self.render_ready = True
        self.render_kind = "still"
        self.render_path = ""
        self.render_error = ""
        self.render_outputs = 0
        self.has_video = False
        self.time_pos = -1.0
        self.render_paused = False

        self.scene_service = False
        self.scene_layer = False
        self.extra_layers = []
        self.per_monitor_layers = {}

    def shell_ping(self):
        self.calls.append("shell_ping")
        return self.shell_ok

    def require_shell(self):
        if not self.shell_ok:
            raise OmarchyUnavailable("The Omarchy shell is not responding")

    def require_background(self):
        if not self.background_enabled:
            from core.wallpaper.desktop import BackgroundDisabled
            raise BackgroundDisabled("Background service disabled")

    def set_suspended(self, value):
        self.calls.append(("set_suspended", value))
        self.suspended_calls.append(value)
        if not self.shell_ok:
            raise OmarchyUnavailable("The Omarchy shell is not responding")
        self.suspended = bool(value)
        self.events.append(("suspend", bool(value)))

    def owe_status(self):
        self.calls.append("owe_status")
        if not self.owe_available:
            raise DesktopUnavailable("OWE is unavailable")
        return {
            "status": "ok",
            "source_path": self.source_path,
            "source_kind": self.source_kind,
            "loaded_path": self.loaded_path,
            "loaded_kind": self.loaded_kind,
            "job_running": self.job_running,
            "media_ready": self.media_ready,
            "engine": self.engine,
            "paused": self.paused,
            "always_animate": False,
            "manual_pause": self.manual_pause,
            "idle_pause": self.idle_pause,
            "fullscreen": False,
            "render_alive": self.render_alive,
            "intro": self.intro,
        }

    def owe_render_status(self):
        self.calls.append("owe_render_status")
        if not self.owe_available:
            raise DesktopUnavailable("OWE is unavailable")
        return {
            "status": "ok",
            "path": self.render_path,
            "kind": self.render_kind,
            "paused": self.render_paused,
            "ready": self.render_ready,
            "outputs": self.render_outputs,
            "has_video": self.has_video,
            "time_pos": self.time_pos,
            "error": self.render_error,
        }

    def owe_refresh(self):
        self.calls.append("owe_refresh")
        self.owe_refresh_calls += 1
        if not self.owe_available:
            raise DesktopUnavailable("OWE is unavailable")
        if self.on_refresh is not None:
            self.on_refresh()

    def monitor_names(self):
        self.calls.append("monitor_names")
        if not self.hypr_available:
            raise DesktopUnavailable("Hyprland is unavailable")
        return list(self.monitors)

    def layer_entries(self):
        self.calls.append("layer_entries")
        if not self.hypr_available:
            raise DesktopUnavailable("Hyprland is unavailable")
        result = {}
        for monitor in self.monitors:
            if monitor in self.per_monitor_layers:
                result[monitor] = copy.deepcopy(self.per_monitor_layers[monitor])
                continue
            entries = [{"level": "0", "namespace": "owe-background", "pid": 100}]
            if self.scene_layer:
                entries.append({"level": "0", "namespace": "linux-wallpaperengine", "pid": 101})
            if self.suspended:
                entries.append({"level": "1", "namespace": "omarchy-background", "pid": 102})
            else:
                entries.append({"level": "0", "namespace": "omarchy-background", "pid": 102})
            entries.extend(copy.deepcopy(self.extra_layers))
            result[monitor] = entries
        return result

    def set_media(self, path):
        path = str(path)
        self.source_path = path
        self.events.append(("background", path))
        if Path(path).suffix.lower() in VIDEO_SUFFIXES:
            self.engine = "renderer"
            self.source_kind = "video"
            self.loaded_path = path
            self.loaded_kind = "video"
            self.render_kind = "video"
            self.render_path = path
            self.render_outputs = 1
            self.has_video = True
            self.time_pos = 1.0
            self.render_ready = True
        else:
            self.engine = "shell"
            self.source_kind = "still"
            self.loaded_path = ""
            self.loaded_kind = ""
            self.render_kind = "still"
            self.render_path = path
            self.render_outputs = 0
            self.has_video = False
            self.time_pos = -1.0
            self.render_ready = True

    def start_scene(self):
        self.scene_service = True
        self.scene_layer = True
        self.engine = "shell"
        self.source_kind = "still"
        self.loaded_path = ""
        self.loaded_kind = ""

    def stop_scene(self):
        self.scene_service = False
        self.scene_layer = False
