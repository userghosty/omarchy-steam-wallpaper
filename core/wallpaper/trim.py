"""Frame-accurate cuts of recordings created by the scene recorder."""

import base64
import json
from fractions import Fraction
import re
import subprocess
import tempfile
from pathlib import Path

from core.wallpaper import local
from core.wallpaper.video import LOCAL_INPUT


def recording(state, row):
    path = Path(row["file"])
    if (path.parent == state / "optimized" and not path.is_symlink() and path.is_file()
            and re.fullmatch(r"Recorded-[0-9]+(?:-\d+p-\d+fps-\d+s-(?:low|medium|high)(?:-\d+)?)?\.mp4", path.name)
            and row["workshopId"] == local.reference_id(path)):
        return path


def loop_filter(start, end, fade, fps):
    """Move the seam inside the clip and blend the tail into the skipped head."""
    if fade not in (250, 500, 1000) or end - start < 3 * fade or fps not in (24, 30, 60):
        raise ValueError("Invalid loop transition or recording rate")
    first = round(start * fps / 1000)
    count = round(end * fps / 1000) - first
    overlap = round(fade * fps / 1000)
    # Both branches share a frame clock. End on the frame immediately before
    # the first output frame, without duplicating it at the wrap.
    graph = (
        f"[0:V:0]trim=start_frame={first}:end_frame={first + count},split=2[a][b];"
        f"[a]trim=start_frame={overlap},setpts=PTS-STARTPTS[body];"
        f"[b]trim=end_frame={overlap},setpts=PTS-STARTPTS[head];"
        f"[body][head]xfade=transition=fade:duration={(overlap-1)/fps:.9f}:"
        f"offset={(count-2*overlap)/fps:.9f}[loop]"
    )
    return ["-filter_complex", graph, "-map", "[loop]", "-frames:v", str(count - overlap)]


def edit(state, key, bounds):
    rows = local.items(state, key)
    source = recording(state, rows[0]) if rows else None
    if not source:
        raise ValueError("Recording unavailable")
    info = json.loads(subprocess.check_output([
        "ffprobe", "-v", "error", *LOCAL_INPUT, "-select_streams", "V:0",
        "-show_entries", "format=duration:stream=avg_frame_rate",
        "-of", "json", str(source)], timeout=10))
    duration = float(info["format"]["duration"])
    command = ["ffmpeg", "-nostdin", "-v", "error", *LOCAL_INPUT]
    if not bounds:
        strip = subprocess.check_output([
            *command, "-i", str(source), "-vf",
            f"fps=8/{duration}:round=up,scale=128:72,tile=8x1", "-frames:v", "1",
            "-c:v", "mjpeg", "-f", "image2pipe", "-"], timeout=45)
        return "data:image/jpeg;base64," + base64.b64encode(strip).decode("ascii")
    start, end, *extra = map(int, bounds)
    (fade,) = extra or [0]
    if start < 0 or end - start < 250 or end > round(duration * 1000) + 1:
        raise ValueError("Invalid trim interval")
    if fade:
        fps = float(Fraction(info["streams"][0]["avg_frame_rate"]))
        options = ["-i", str(source), *loop_filter(start, end, fade, fps)]
        name = f"Loop-{source.stem[9:]}-{start}-{end}-{fade}.mp4"
    else:
        options = ["-ss", f"{start/1000:.3f}", "-i", str(source),
                   "-t", f"{(end-start)/1000:.3f}", "-map", "0:V:0"]
        name = f"Trim-{source.stem[9:]}-{start}-{end}.mp4"
    with tempfile.TemporaryDirectory(dir=source.parent) as temp:
        output = Path(temp) / "cut.mp4"
        subprocess.run([
            *command, *options, "-an",
            "-c:v", "libx264", "-preset", "veryfast", "-crf", "17",
            "-pix_fmt", "yuv420p", str(output)], check=True, timeout=600)
        dest = source.with_name(name)
        return local.import_generated(state, output, dest)
