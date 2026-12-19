"""Extract embedded video or record rendered scene frames as a local video."""

import os
import select
import signal
import shutil
import sys
import time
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
        return local.import_generated(state, output, dest)


def supports_recording(renderer):
    help_text = subprocess.check_output([renderer, "--help"], stderr=subprocess.STDOUT, timeout=5)
    return all(flag in help_text for flag in (b"--screenshot-sequence", b"--screenshot-count", b"--window"))


def recording_tools(player):
    from core.wallpaper.renderer import MissingRenderer
    try:
        renderer, assets = player.scene_tools()
        if supports_recording(renderer):
            return renderer, assets
    except (MissingRenderer, OSError, subprocess.SubprocessError):
        pass
    return None


def scene_method(item):
    package = Path(item["dir"]) / "scene.pkg"
    try:
        with package.open("rb") as stream:
            if stream.read(8) != b"\x08\0\0\0PKGV":
                return ""
            stream.seek(0)
            video_region(stream)
            return "optimize"
    except NoVideo:
        return "record-scene"
    except OSError:
        return ""


def annotate_scenes(rows, player):
    scenes = [row for row in rows if row["kind"] == "scene"]
    if not scenes:
        return
    encoder = bool(shutil.which("ffmpeg") and shutil.which("ffprobe"))
    renderer = bool(encoder and recording_tools(player))
    for item in scenes:
        method = scene_method(item)
        item.update(canExtract=encoder and method == "optimize",
                    canRecord=renderer and bool(method), hasEncoder=encoder,
                    hasPackage=bool(method))


CAPTURE_TIMEOUT = 1800
FRAME_TIMEOUT = 45
MIN_FREE_BYTES = 128 * 1024**2


def remaining(deadline):
    seconds = deadline - time.monotonic()
    if seconds <= 0:
        raise TimeoutError("Scene capture timed out")
    return seconds


def send_frame(frame, pipe, deadline):
    fd = pipe.fileno()
    with frame.open("rb") as stream:
        while chunk := stream.read(256 * 1024):
            pending = memoryview(chunk)
            while pending:
                if not select.select([], [fd], [], min(0.25, remaining(deadline)))[1]:
                    if shutil.disk_usage(frame.parent).free < MIN_FREE_BYTES:
                        raise OSError("Insufficient space for scene capture")
                    continue
                try:
                    pending = pending[os.write(fd, pending):]
                except BlockingIOError:
                    continue


def capture_frames(folder, command, fps, count, crf):
    encode = ["ffmpeg", "-nostdin", "-v", "error", "-f", "image2pipe", "-framerate", str(fps),
              "-c:v", "bmp", "-i", "pipe:0", "-an", "-c:v", "libx264", "-preset", "veryfast",
              "-pix_fmt", "yuv420p", "-crf", str(crf), "output.mp4"]
    end = time.monotonic() + CAPTURE_TIMEOUT
    processes = []
    try:
        encoder = subprocess.Popen(encode, cwd=folder, stdin=subprocess.PIPE, bufsize=0,
                                   start_new_session=True)
        processes.append(encoder)
        os.set_blocking(encoder.stdin.fileno(), False)
        renderer = subprocess.Popen(command, cwd=folder, stdout=subprocess.DEVNULL,
                                    stderr=subprocess.DEVNULL, start_new_session=True)
        processes.append(renderer)
        last = -1
        for index in range(count):
            frame = folder / f"frame{index:04d}.bmp"
            # The next file signals that the renderer finished writing this one.
            following = folder / f"frame{index+1:04d}.bmp"
            deadline = min(end, time.monotonic() + FRAME_TIMEOUT)
            while True:
                remaining(deadline)
                if encoder.poll() is not None:
                    raise RuntimeError("Encoder exited before capture finished")
                if shutil.disk_usage(folder).free < MIN_FREE_BYTES:
                    raise OSError("Insufficient space for scene capture")
                if renderer.poll() is not None or following.exists():
                    break
                time.sleep(0.03)
            send_frame(frame, encoder.stdin, deadline)
            frame.unlink()
            percent = (index + 1) * 99 // count
            if percent != last:
                print(f"capture:{percent}", file=sys.stderr, flush=True)
                last = percent
        encoder.stdin.close()
        if renderer.wait(timeout=min(10, remaining(end))) or encoder.wait(timeout=min(60, remaining(end))):
            raise RuntimeError("Scene capture failed")
    finally:
        for process in reversed(processes):
            try:
                os.killpg(process.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
            process.wait()
        if processes:
            processes[0].stdin.close()


def record_scene(state, item, tools, height="720", fps="24", duration="10", quality="medium"):
    renderer, assets = tools
    widths = {"720": 1280, "1080": 1920, "1440": 2560}
    crfs = {"low": 26, "medium": 21, "high": 17}
    if (height not in widths or fps not in ("24", "30", "60")
            or duration not in ("10", "15", "30", "60") or quality not in crfs):
        raise ValueError("Invalid recording settings")
    count = int(fps) * int(duration)
    folder = state / "optimized"
    folder.mkdir(parents=True, exist_ok=True)
    command = [
        renderer, "--assets-dir", assets, "--window", f"0x0x{widths[height]}x{height}",
        "--silent", "--disable-mouse", "--no-fullscreen-pause", "--fps", fps,
        "--screenshot", "frame%04d.bmp", "--screenshot-sequence",
        "--screenshot-delay", "1", "--screenshot-count", str(count), item["dir"],
    ]
    with tempfile.TemporaryDirectory(dir=folder) as temp:
        capture_frames(Path(temp), command, fps, count, crfs[quality])
        name = f"Recorded-{item['workshopId']}-{height}p-{fps}fps-{duration}s-{quality}.mp4"
        dest = folder / name
        return local.import_generated(state, Path(temp) / "output.mp4", dest)
