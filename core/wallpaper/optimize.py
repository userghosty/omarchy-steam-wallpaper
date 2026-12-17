"""Extract a single uncompressed MP4 texture from a Workshop scene."""

import os
import subprocess
import tempfile
from pathlib import Path

from core.wallpaper import local
from core.wallpaper.video import LOCAL_INPUT


class NoVideo(ValueError):
    pass


def number(stream):
    data = stream.read(4)
    if len(data) != 4:
        raise NoVideo()
    return int.from_bytes(data, "little")


def video_region(stream):
    size = os.fstat(stream.fileno()).st_size
    if number(stream) != 8 or stream.read(8) != b"PKGV0023":
        raise NoVideo()
    count = number(stream)
    if count > 16384:
        raise NoVideo()
    textures = []
    for _ in range(count):
        length = number(stream)
        if not 0 < length <= 1024:
            raise NoVideo()
        name = stream.read(length)
        offset, length = number(stream), number(stream)
        if name.lower().endswith(b".tex"):
            textures.append((offset, length))
    base = stream.tell()
    found = None
    for offset, length in textures:
        if base + offset + length > size:
            raise NoVideo()
        stream.seek(base + offset)
        header = stream.read(min(length, 128))
        if not header.startswith(b"TEXV0005\0TEXI0001\0"):
            continue
        # The texture stores the payload length just before the MP4's ftyp box.
        start = header.find(b"ftyp") - 4
        if start < 8 or int.from_bytes(header[start-4:start], "little") != length - start:
            continue
        if found or length > 512 * 1024 * 1024:
            raise NoVideo()
        found = (base + offset + start, length - start)
    if not found:
        raise NoVideo()
    return found


def optimize(state, item):
    folder = state / "optimized"
    folder.mkdir(parents=True, exist_ok=True)
    package = Path(item["dir"]) / "scene.pkg"
    with package.open("rb") as stream, tempfile.TemporaryDirectory(dir=folder) as temp:
        offset, remaining = video_region(stream)
        stream.seek(offset)
        source = Path(temp) / "source.mp4"
        with source.open("wb") as target:
            while remaining:
                chunk = stream.read(min(remaining, 1024 * 1024))
                if not chunk:
                    raise NoVideo()
                target.write(chunk)
                remaining -= len(chunk)
        output = Path(temp) / "output.mp4"
        subprocess.run([
            "ffmpeg", "-nostdin", "-v", "error", *LOCAL_INPUT, "-i", str(source),
            "-map", "0:V:0", "-an", "-map_metadata", "-1", "-map_chapters", "-1",
            "-vf", "fps=30,scale=1920:1080:force_original_aspect_ratio=decrease:force_divisible_by=2",
            "-c:v", "libx264", "-pix_fmt", "yuv420p", "-preset", "veryfast", "-crf", "17",
            str(output),
        ], check=True, timeout=600, stderr=subprocess.DEVNULL)
        dest = folder / ("Optimized-" + item["workshopId"] + ".mp4")
        output.replace(dest)
        return local.import_video(state, str(dest))
