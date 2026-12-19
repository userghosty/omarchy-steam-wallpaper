"""Prepare cached video copies for the selected playback settings."""

import fcntl
import hashlib
import json
import os
import re
import select
import signal
import subprocess
import tempfile
import time
from contextlib import contextmanager
from fractions import Fraction
from pathlib import Path

from core.paths import current_background
from core.wallpaper.state import read_state, save_state

LOCAL_INPUT = ("-protocol_whitelist", "file", "-format_whitelist", "mov,matroska,webm")
CACHE_LIMITS_MIB = (0, 512, 1024, 2048, 5120, 10240)
STALL_TIMEOUT = 120
MAX_CONVERSION_TIME = 1800


class ConversionCancelled(Exception):
    pass


class CacheBusy(Exception):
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


def cache_dir(state):
    return Path(state) / "video-cache"


def cache_files(state):
    cache = cache_dir(state)
    if not cache.is_dir():
        return []
    return sorted(path for path in cache.iterdir() if path.is_file())


def resolved_path(path):
    try:
        return path.resolve()
    except (OSError, RuntimeError):
        return path


def active_cache_files(state, files=None):
    files = files if files is not None else cache_files(state)
    candidates = set()
    background = current_background()
    if background.exists():
        candidates.add(resolved_path(background))
    playback = Path(state) / "playback.json"
    if playback.is_file():
        try:
            data = read_state(playback)
        except ValueError:
            data = {}
        if isinstance(data, dict):
            for key in ("target", "restore"):
                target = data.get(key)
                if isinstance(target, str) and target:
                    try:
                        candidates.add(Path(target).resolve(strict=True))
                    except (OSError, RuntimeError):
                        pass
    if not candidates:
        return set()
    return {path for path in files if resolved_path(path) in candidates}


def protected_cache_files(state, files=None):
    protected = active_cache_files(state, files)
    # A user may import a generated copy as a personal wallpaper.
    for reference in (Path(state) / "videos").glob("local-*.json"):
        item = read_state(reference)
        if isinstance(item, dict) and isinstance(item.get("file"), str):
            protected.add(Path(item["file"]))
    return protected


def cache_limit(state):
    data = read_state(Path(state) / "cache-limit.json")
    limit = data.get("limitMiB", 0) if isinstance(data, dict) else None
    if type(limit) is not int or limit not in CACHE_LIMITS_MIB:
        raise ValueError("Invalid cache limit")
    return limit


def enforce_cache_limit(state):
    """Run while holding the playback lock, after the new target has been saved."""
    limit = cache_limit(state) * 1024 * 1024
    if not limit:
        return
    files = cache_files(state)
    sizes = {path: path.stat() for path in files}
    excess = sum(stat.st_size for stat in sizes.values()) - limit
    if excess <= 0:
        return
    protected = protected_cache_files(state, files)
    for path in sorted(files, key=lambda item: sizes[item].st_mtime_ns):
        if path in protected or path.is_symlink() or not re.fullmatch(r"[a-f0-9]{64}\.(?:mp4|mkv)", path.name):
            continue
        path.unlink()
        excess -= sizes[path].st_size
        if excess <= 0:
            break


def set_cache_limit(state, value):
    if value not in {str(limit) for limit in CACHE_LIMITS_MIB}:
        raise ValueError("Invalid cache limit")
    with state_lock(state):
        save_state(Path(state) / "cache-limit.json", {"limitMiB": int(value)})
        enforce_cache_limit(state)
        return cache_info(state)


def cache_info(state):
    sizes = {}
    for path in cache_files(state):
        try:
            sizes[path] = path.stat().st_size
        except FileNotFoundError:
            pass
    active = [path for path in active_cache_files(state, list(sizes)) if path in sizes]
    return {
        "limitMiB": cache_limit(state),
        "bytes": sum(sizes.values()),
        "files": len(sizes),
        "activeBytes": sum(sizes[path] for path in active),
        "activeFiles": len(active),
        "active": str(active[0]) if active else "",
    }


@contextmanager
def state_lock(state):
    state = Path(state)
    state.mkdir(parents=True, exist_ok=True)
    with (state / "lock").open("w") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError as error:
            raise CacheBusy() from error
        try:
            yield
        finally:
            fcntl.flock(lock, fcntl.LOCK_UN)


def clean_cache(state):
    with state_lock(state):
        protected = protected_cache_files(state)
        freed_bytes = 0
        freed_files = 0
        for path in cache_files(state):
            if path in protected:
                continue
            try:
                size = path.stat().st_size
                path.unlink()
            except FileNotFoundError:
                continue
            freed_bytes += size
            freed_files += 1
        info = cache_info(state)
    info["freedBytes"] = freed_bytes
    info["freedFiles"] = freed_files
    return info


def prepare_video(source, state, *, personal=False):
    settings_file = state / "render-settings.json"
    passthrough = not settings_file.exists()
    if passthrough and not personal:
        return source
    settings = read_state(settings_file)
    fps = settings.get("fps", 30)
    quality = settings.get("quality", "full")
    if fps not in (15, 30, 60, 120) or quality not in ("full", "half", "quarter"):
        raise ValueError("Invalid rendering settings")
    source = Path(source).resolve(strict=True)
    info = source.stat()
    signature = [str(source), info.st_size, info.st_mtime_ns, fps, quality]
    if personal:
        signature.extend(["local-only", info.st_ctime_ns, info.st_ino, passthrough])
    key = hashlib.sha256(json.dumps(signature).encode()).hexdigest()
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
