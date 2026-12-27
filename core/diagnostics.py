"""Report missing tools by feature without accessing a Steam session."""

import shutil
import subprocess
import sys

from core.desktop import legacy
from core.paths import find_tool
from core.wallpaper.optimize import supports_recording
from core.wallpaper.playback import Wallpaper


def missing(*programs):
    return [name for name in programs if not shutil.which(name)]


def check_tools(settings):
    renderer, assets = Wallpaper(settings).scene_paths()
    scene = []
    if not renderer:
        scene.append("linux-wallpaperengine")
    if not assets:
        scene.append("assets")
    video = missing("ffmpeg", "ffprobe")
    recording = scene + video
    if renderer and assets:
        try:
            if not supports_recording(renderer):
                recording.append("sequence")
        except (OSError, subprocess.SubprocessError):
            recording.append("probeFailed")
    return {
        "widget": (missing("python", "curl", "inotifywait") if legacy() else missing("curl")) + (["Python ≥ 3.9"] if sys.version_info < (3, 9) else []),
        "video": video,
        "downloads": [] if find_tool(settings, "steamcmd", "steamcmd") else ["SteamCMD"],
        "scenes": scene,
        "recording": recording,
    }
