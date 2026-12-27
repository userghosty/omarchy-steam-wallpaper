"""Inspect and control the desktop background stack without owning it."""

import json
import subprocess


SHELL_NAMESPACE = "omarchy-background"
OWE_NAMESPACE = "owe-background"
SCENE_NAMESPACES = {"linux-wallpaperengine", "desktop"}

VIDEO_SUFFIXES = {".mp4", ".webm", ".mkv", ".mov", ".m4v"}


class DesktopError(RuntimeError):
    """Base class for desktop runtime failures."""


class DesktopUnavailable(DesktopError):
    """A query could not read the desktop state right now."""


class OmarchyUnavailable(DesktopUnavailable):
    """The Omarchy shell IPC or its background service did not respond."""


class BackgroundDisabled(DesktopUnavailable):
    """The built-in background service was explicitly disabled."""


class PlaybackFailed(DesktopError):
    """The desktop did not visibly confirm the requested wallpaper."""


class WallpaperMissing(DesktopError):
    """A selected wallpaper source or prepared copy no longer exists."""


def _layer_summary(entries):
    shell = False
    owe = False
    scene = False
    click_layer = False
    for entry in entries:
        if not isinstance(entry, dict):
            continue
        namespace = entry.get("namespace")
        try:
            level = int(entry.get("level"))
        except (TypeError, ValueError):
            level = -1
        if namespace == SHELL_NAMESPACE:
            if level == 0:
                shell = True
            elif level == 1:
                click_layer = True
        elif namespace == OWE_NAMESPACE:
            owe = True
        elif namespace in SCENE_NAMESPACES:
            scene = True
    return {"shell": shell, "owe": owe, "scene": scene, "clicks": click_layer}


class Desktop:
    """Thin adapter around Omarchy shell IPC, OWE and Hyprland layer queries."""

    command_timeout = 4.0

    def _run(self, args, timeout=None):
        return subprocess.run(
            args, capture_output=True, text=True,
            timeout=self.command_timeout if timeout is None else timeout,
        )

    def _json(self, args):
        try:
            output = subprocess.check_output(
                args, text=True, stderr=subprocess.DEVNULL, timeout=self.command_timeout,
            )
            data = json.loads(output)
        except (OSError, subprocess.SubprocessError, ValueError) as error:
            raise DesktopUnavailable(f"Cannot read desktop state: {error}") from error
        return data

    def shell_ping(self):
        try:
            result = self._run(["omarchy-shell", "shell", "ping"])
        except (OSError, subprocess.SubprocessError):
            return False
        return result.returncode == 0 and result.stdout.strip() == "ok"

    def require_shell(self):
        if not self.shell_ping():
            raise OmarchyUnavailable("The Omarchy shell is not responding")

    def background_enabled(self):
        plugins = self._json(["omarchy-shell", "shell", "listPlugins"])
        if not isinstance(plugins, list):
            raise DesktopUnavailable("Invalid shell plugin list")
        return not any(isinstance(plugin, dict) and plugin.get("id") == "omarchy.background"
                       and plugin.get("enabled") is False for plugin in plugins)

    def require_background(self):
        if not self.background_enabled():
            raise BackgroundDisabled("Enable omarchy.background to use scenes and still backgrounds")

    def set_suspended(self, value):
        try:
            result = self._run([
                "omarchy-shell", "background", "setSuspended",
                "true" if value else "false",
            ])
        except (OSError, subprocess.SubprocessError) as error:
            raise OmarchyUnavailable(f"Could not contact the Omarchy shell: {error}") from error
        if result.returncode != 0:
            if value and not self.background_enabled():
                return
            raise OmarchyUnavailable("The Omarchy background service did not accept the change")

    def owe_status(self):
        data = self._json(["owe", "status"])
        if not isinstance(data, dict):
            raise DesktopUnavailable("Invalid OWE status")
        return data

    def owe_render_status(self):
        data = self._json(["owe", "render-status"])
        if not isinstance(data, dict):
            raise DesktopUnavailable("Invalid OWE render status")
        return data

    def owe_refresh(self):
        try:
            result = self._run(["owe", "refresh"])
        except (OSError, subprocess.SubprocessError) as error:
            raise DesktopUnavailable(f"Could not refresh OWE: {error}") from error
        if result.returncode != 0:
            raise DesktopUnavailable("OWE did not accept the refresh")

    def monitor_names(self):
        data = self._json(["hyprctl", "monitors", "-j"])
        if not isinstance(data, list):
            raise DesktopUnavailable("Invalid monitor list")
        names = []
        for monitor in data:
            if not isinstance(monitor, dict):
                continue
            name = monitor.get("name")
            if isinstance(name, str) and name and not monitor.get("disabled"):
                names.append(name)
        return names

    def layer_entries(self):
        data = self._json(["hyprctl", "layers", "-j"])
        if not isinstance(data, dict):
            raise DesktopUnavailable("Invalid layer list")
        result = {}
        for monitor, body in data.items():
            entries = []
            levels = body.get("levels", {}) if isinstance(body, dict) else {}
            if isinstance(levels, dict):
                for level, layers in levels.items():
                    if not isinstance(layers, list):
                        continue
                    for layer in layers:
                        if not isinstance(layer, dict):
                            continue
                        entries.append({
                            "level": level,
                            "namespace": str(layer.get("namespace") or ""),
                            "pid": layer.get("pid"),
                        })
            result[str(monitor)] = entries
        return result


def layer_summary(entries):
    return _layer_summary(entries)
