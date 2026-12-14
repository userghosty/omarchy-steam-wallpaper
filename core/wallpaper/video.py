"""Prepare cached video copies for the selected playback settings."""

import hashlib
import json
import os
import subprocess
import tempfile
from pathlib import Path

from core.wallpaper.state import read_state


def prepare_video(source, state):
    settings_file = state / "render-settings.json"
    if not settings_file.exists():
        return source
    settings = read_state(settings_file)
    fps = settings.get("fps", 30)
    quality = settings.get("quality", "full")
    if fps not in (15, 30, 60, 120) or quality not in ("full", "half", "quarter"):
        raise ValueError("Invalid rendering settings")
    source = Path(source).resolve(strict=True)
    info = source.stat()
    key = hashlib.sha256(json.dumps([str(source), info.st_size, info.st_mtime_ns, fps, quality]).encode()).hexdigest()
    cache = state / "video-cache"
    cache.mkdir(parents=True, exist_ok=True)
    target = cache / (key + ".mp4")
    if target.is_file() and target.stat().st_size:
        return str(target)
    # The output frame rate is capped, never increased above the source rate.
    probe = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
                            "stream=avg_frame_rate", "-of", "default=noprint_wrappers=1:nokey=1", str(source)],
                           check=True, capture_output=True, text=True, timeout=30)
    from fractions import Fraction
    try:
        source_fps = float(Fraction(probe.stdout.strip()))
    except (ValueError, ZeroDivisionError):
        raise ValueError("Unable to determine video frame rate")
    if source_fps <= 0:
        raise ValueError("Unable to determine video frame rate")
    filters = []
    if source_fps > fps:
        filters.append(f"fps={fps}")
    factor = {"full": 1, "half": 2, "quarter": 4}[quality]
    filters.append(f"scale=trunc(iw/{factor}/2)*2:trunc(ih/{factor}/2)*2")
    fd, pending = tempfile.mkstemp(prefix="video-", suffix=".mp4", dir=cache)
    os.close(fd)
    try:
        subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-y", "-i", str(source), "-map", "0:v:0",
                        "-an", "-vf", ",".join(filters), "-c:v", "libx264", "-preset", "veryfast", "-crf", "20",
                        "-pix_fmt", "yuv420p", "-movflags", "+faststart", pending], check=True)
        os.replace(pending, target)
    finally:
        if os.path.exists(pending):
            os.unlink(pending)
    return str(target)
