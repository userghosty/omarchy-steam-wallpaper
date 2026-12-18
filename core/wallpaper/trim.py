"""Frame-accurate cuts of recordings created by the scene recorder."""

import base64
import re
import subprocess
import tempfile
from pathlib import Path

from core.wallpaper import local
from core.wallpaper.video import LOCAL_INPUT


def recording(state, row):
    path = Path(row["file"])
    if (path.parent == state / "optimized" and not path.is_symlink() and path.is_file()
            and re.fullmatch(r"Recorded-[0-9]+(?:-\d+p-\d+fps-\d+s-(?:low|medium|high))?\.mp4", path.name)
            and row["workshopId"] == local.reference_id(path)):
        return path


def edit(state, key, bounds):
    rows = local.items(state, key)
    source = recording(state, rows[0]) if rows else None
    if not source:
        raise ValueError("Recording unavailable")
    duration = float(subprocess.check_output([
        "ffprobe", "-v", "error", *LOCAL_INPUT, "-show_entries", "format=duration",
        "-of", "csv=p=0", str(source)], timeout=10))
    command = ["ffmpeg", "-nostdin", "-v", "error", *LOCAL_INPUT]
    if not bounds:
        strip = subprocess.check_output([
            *command, "-i", str(source), "-vf",
            f"fps=8/{duration}:round=up,scale=128:72,tile=8x1", "-frames:v", "1",
            "-c:v", "mjpeg", "-f", "image2pipe", "-"], timeout=45)
        return "data:image/jpeg;base64," + base64.b64encode(strip).decode("ascii")
    start, end = map(int, bounds)
    if start < 0 or end - start < 250 or end > round(duration * 1000) + 1:
        raise ValueError("Invalid trim interval")
    with tempfile.TemporaryDirectory(dir=source.parent) as temp:
        output = Path(temp) / "cut.mp4"
        subprocess.run([
            *command, "-ss", f"{start/1000:.3f}", "-i", str(source),
            "-t", f"{(end-start)/1000:.3f}", "-map", "0:V:0", "-an",
            "-c:v", "libx264", "-preset", "veryfast", "-crf", "17",
            "-pix_fmt", "yuv420p", str(output)], check=True, timeout=600)
        dest = source.with_name(f"Trim-{source.stem[9:]}-{start}-{end}.mp4")
        output.replace(dest)
        return local.import_video(state, str(dest))
