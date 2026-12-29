"""Prepare cached video copies for the selected playback settings."""

import hashlib
import json
import os
import select
import signal
import subprocess
import tempfile
import time
from fractions import Fraction
from pathlib import Path

from core.wallpaper.cache import cache_dir, cache_info, clean_cache, enforce_cache_limit, set_cache_limit
from core.wallpaper.state import CacheBusy, read_state, state_lock

LOCAL_INPUT = ("-protocol_whitelist", "file", "-format_whitelist", "mov,matroska,webm")
STALL_TIMEOUT = 120
MAX_CONVERSION_TIME = 1800


class ConversionCancelled(Exception):
    pass


def emit(event, value):
    print(f"video-{event}:{value}", flush=True)


def progress_seconds(line):
    if "=" not in line:
        return None
    key, value = line.split("=", 1)
    if key == "out_time":
        try:
            hours, minutes, seconds = value.split(":")
            return int(hours) * 3600 + int(minutes) * 60 + float(seconds)
        except (TypeError, ValueError):
            return None
    if key in ("out_time_us", "out_time_ms"):
        try:
            return float(value) / 1_000_000
        except (TypeError, ValueError):
            return None
    return None


def kill_process(process):
    if process is None:
        return
    try:
        os.killpg(process.pid, signal.SIGTERM)
    except ProcessLookupError:
        pass
    try:
        process.wait(timeout=3)
    except subprocess.TimeoutExpired:
        try:
            os.killpg(process.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass
        process.wait()


def run_probe(command, context):
    process = subprocess.Popen(command, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                               text=True, start_new_session=True)
    context["process"] = process
    try:
        if context["cancelled"]:
            raise ConversionCancelled()
        deadline = time.monotonic() + 30
        while True:
            if context["cancelled"]:
                raise ConversionCancelled()
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise TimeoutError("Video probe timed out")
            try:
                stdout, stderr = process.communicate(timeout=min(0.25, remaining))
                break
            except subprocess.TimeoutExpired:
                continue
        if context["cancelled"]:
            raise ConversionCancelled()
        if process.returncode:
            raise subprocess.CalledProcessError(process.returncode, command, output=stdout, stderr=stderr)
        return stdout
    except BaseException:
        kill_process(process)
        raise
    finally:
        context["process"] = None
        process.stdout.close()
        process.stderr.close()


def run_ffmpeg(command, duration, context):
    process = subprocess.Popen(command, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                               start_new_session=True)
    context["process"] = process
    try:
        if context["cancelled"]:
            raise ConversionCancelled()
        emit("stage", "converting")
        deadline = time.monotonic() + MAX_CONVERSION_TIME
        last_progress = time.monotonic()
        fd = process.stdout.fileno()
        buffer = b""
        unknown_sent = False
        while True:
            if context["cancelled"]:
                raise ConversionCancelled()
            now = time.monotonic()
            wait = min(deadline - now, last_progress + STALL_TIMEOUT - now)
            if wait <= 0:
                raise TimeoutError("Video conversion timed out")
            readable, _, _ = select.select([fd], [], [], min(wait, 0.25))
            if readable:
                chunk = os.read(fd, 4096)
                if not chunk:
                    break
                buffer += chunk
                while b"\n" in buffer:
                    line, buffer = buffer.split(b"\n", 1)
                    elapsed = progress_seconds(line.decode("utf-8", "replace").strip())
                    if elapsed is not None:
                        last_progress = time.monotonic()
                        if duration:
                            percent = min(100, max(0, int(elapsed / duration * 100)))
                            emit("progress", str(percent))
                        elif not unknown_sent:
                            emit("progress", "unknown")
                            unknown_sent = True
        # EOF can precede exit. Keep the same stall deadline and cancellation checks.
        while True:
            if context["cancelled"]:
                raise ConversionCancelled()
            remaining = min(deadline, last_progress + STALL_TIMEOUT) - time.monotonic()
            if remaining <= 0:
                raise TimeoutError("Video conversion timed out")
            try:
                code = process.wait(timeout=min(remaining, 0.25))
                break
            except subprocess.TimeoutExpired:
                continue
        if context["cancelled"]:
            raise ConversionCancelled()
        if code != 0:
            raise subprocess.CalledProcessError(code, command)
    except BaseException:
        kill_process(process)
        raise
    finally:
        process.stdout.close()
        context["process"] = None


def video_settings(state):
    path = state / "render-settings.json"
    if not path.exists():
        return {}
    settings = read_state(path)
    return {"fps": settings.get("fps", 30), "quality": settings.get("quality", "full")}


def cache_key(signature):
    return hashlib.sha256(json.dumps(signature).encode()).hexdigest()


def prepare_video(source, state, *, personal=False, settings=None):
    if settings is None:
        settings = video_settings(state)
    passthrough = not settings
    if passthrough and not personal:
        return source
    fps = settings.get("fps", 30)
    quality = settings.get("quality", "full")
    if fps not in (15, 30, 60, 120) or quality not in ("full", "half", "quarter"):
        raise ValueError("Invalid rendering settings")
    source = Path(source).resolve(strict=True)
    info = source.stat()
    signature = [str(source), info.st_size, info.st_mtime_ns, fps, quality]
    if personal:
        signature.extend(["local-only", info.st_ctime_ns, info.st_ino, passthrough])
    key = cache_key(signature)
    cache = cache_dir(state)
    cache.mkdir(parents=True, exist_ok=True)
    suffix = ".mkv" if passthrough else ".mp4"
    target = cache / (key + suffix)
    if not target.is_symlink() and target.is_file() and target.stat().st_size:
        emit("stage", "done")
        return str(target)

    context = {"process": None, "cancelled": False}
    previous_handler = signal.getsignal(signal.SIGTERM)

    def on_term(_signum, _frame):
        context["cancelled"] = True
        process = context["process"]
        if process is not None:
            try:
                os.killpg(process.pid, signal.SIGTERM)
            except ProcessLookupError:
                pass

    signal.signal(signal.SIGTERM, on_term)
    try:
        probe_command = ["ffprobe", "-v", "error", *LOCAL_INPUT, "-select_streams", "V:0",
                         "-show_entries", "stream=avg_frame_rate,duration:format=duration",
                         "-of", "json", str(source)]
        data = json.loads(run_probe(probe_command, context))
        streams = data.get("streams") or [{}]
        try:
            source_fps = float(Fraction(streams[0].get("avg_frame_rate") or ""))
        except (TypeError, ValueError, ZeroDivisionError):
            raise ValueError("Unable to determine video frame rate")
        if source_fps <= 0:
            raise ValueError("Unable to determine video frame rate")
        raw_duration = streams[0].get("duration") or (data.get("format") or {}).get("duration")
        try:
            duration = float(raw_duration)
        except (TypeError, ValueError):
            duration = None
        if duration is not None and duration <= 0:
            duration = None

        # The output frame rate is capped, never increased above the source rate.
        filters = []
        if source_fps > fps:
            filters.append(f"fps={fps}")
        factor = {"full": 1, "half": 2, "quarter": 4}[quality]
        filters.append(f"scale=trunc(iw/{factor}/2)*2:trunc(ih/{factor}/2)*2")
        # Remux the original video stream when no conversion was requested.
        encoding = ["-c:v", "copy"] if passthrough else [
            "-vf", ",".join(filters), "-c:v", "libx264", "-preset", "veryfast", "-crf", "20",
            "-pix_fmt", "yuv420p", "-movflags", "+faststart",
        ]
        fd, pending = tempfile.mkstemp(prefix="video-", suffix=suffix, dir=cache)
        os.close(fd)
        try:
            command = ["ffmpeg", "-nostdin", "-v", "error", "-y", *LOCAL_INPUT, "-i", str(source),
                       "-map", "0:V:0", "-an", "-map_metadata", "-1", "-map_chapters", "-1",
                       *encoding, "-progress", "pipe:1", "-nostats", pending]
            run_ffmpeg(command, duration, context)
            os.replace(pending, target)
            emit("stage", "done")
        finally:
            if os.path.exists(pending):
                os.unlink(pending)
        return str(target)
    finally:
        signal.signal(signal.SIGTERM, previous_handler)
