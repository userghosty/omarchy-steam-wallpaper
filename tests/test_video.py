import fcntl
import json
import os
import shutil
import signal
import subprocess
import tempfile
import unittest
from unittest.mock import patch
from pathlib import Path

from core.wallpaper.cache import cache_info, clean_cache, enforce_cache_limit, set_cache_limit
from core.wallpaper.state import CacheBusy
from core.wallpaper.video import ConversionCancelled, prepare_video


class FakeProcess:
    """A completed process with a readable stdout pipe and a controllable exit code."""

    def __init__(self, data=b"", code=0, on_start=None):
        self.stdout = tempfile.TemporaryFile()
        self.stdout.write(data)
        self.stdout.seek(0)
        self.pid = os.getpid()
        self.code = code
        self.returncode = None
        if on_start:
            on_start()

    def poll(self):
        return self.returncode

    def wait(self, timeout=None):
        self.returncode = self.code
        return self.code


def probe_result(fps="30/1", duration="2"):
    data = {"streams": [{"avg_frame_rate": fps, "duration": duration}], "format": {"duration": duration}}
    return subprocess.CompletedProcess(["ffprobe"], 0, stdout=json.dumps(data))


class VideoPreparationTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        root = Path(self.tmp.name)
        self.original = root / "original.mp4"
        self.original.write_bytes(b"original")
        self.state = root / "state"
        self.state.mkdir()
        (self.state / "render-settings.json").write_text(json.dumps({"fps": 15, "quality": "half"}))

    def test_progress_is_emitted_from_ffmpeg_output(self):
        process = FakeProcess(b"out_time=00:00:00.50\nout_time=00:00:01.00\nprogress=end\n")
        events = []
        with patch("core.wallpaper.video.run_probe", return_value=probe_result().stdout), \
             patch("core.wallpaper.video.subprocess.Popen", return_value=process), \
             patch("core.wallpaper.video.emit", side_effect=lambda event, value: events.append((event, value))), \
             patch("core.wallpaper.video.os.killpg"):
            prepare_video(self.original, self.state)
        self.assertIn(("stage", "converting"), events)
        self.assertIn(("progress", "25"), events)
        self.assertIn(("progress", "50"), events)
        self.assertIn(("stage", "done"), events)

    def test_unknown_duration_reports_unknown_progress(self):
        process = FakeProcess(b"out_time=00:00:00.50\n")
        events = []
        with patch("core.wallpaper.video.run_probe", return_value=probe_result(duration=None).stdout), \
             patch("core.wallpaper.video.subprocess.Popen", return_value=process), \
             patch("core.wallpaper.video.emit", side_effect=lambda event, value: events.append((event, value))), \
             patch("core.wallpaper.video.os.killpg"):
            prepare_video(self.original, self.state)
        self.assertIn(("progress", "unknown"), events)

    def test_stalled_conversion_is_stopped_and_partial_file_removed(self):
        process = FakeProcess()
        with patch("core.wallpaper.video.STALL_TIMEOUT", 0.01), \
             patch("core.wallpaper.video.select.select", return_value=([], [], [])), \
             patch("core.wallpaper.video.run_probe", return_value=probe_result().stdout), \
             patch("core.wallpaper.video.subprocess.Popen", return_value=process), \
             patch("core.wallpaper.video.emit"), \
             patch("core.wallpaper.video.os.killpg") as kill:
            with self.assertRaisesRegex(TimeoutError, "timed out"):
                prepare_video(self.original, self.state)
        kill.assert_called()
        self.assertEqual(list((self.state / "video-cache").iterdir()), [])

    def test_sigterm_cancels_and_removes_partial_file(self):
        handlers = {}

        def remember(sig, handler):
            handlers[sig] = handler
            return signal.SIG_DFL

        def start_process(*_args, **_kwargs):
            return FakeProcess(b"out_time=00:00:00.50\n",
                               on_start=lambda: handlers[signal.SIGTERM](signal.SIGTERM, None))

        with patch("core.wallpaper.video.signal.signal", side_effect=remember), \
             patch("core.wallpaper.video.run_probe", return_value=probe_result().stdout), \
             patch("core.wallpaper.video.subprocess.Popen", side_effect=start_process), \
             patch("core.wallpaper.video.emit"), \
             patch("core.wallpaper.video.os.killpg") as kill:
            with self.assertRaises(ConversionCancelled):
                prepare_video(self.original, self.state)
        kill.assert_called()
        self.assertEqual(list((self.state / "video-cache").iterdir()), [])

    def test_failed_conversion_keeps_original_and_cleans_partial_file(self):
        process = FakeProcess(b"progress=end\n", code=1)
        with patch("core.wallpaper.video.run_probe", return_value=probe_result().stdout), \
             patch("core.wallpaper.video.subprocess.Popen", return_value=process), \
             patch("core.wallpaper.video.emit"), \
             patch("core.wallpaper.video.os.killpg"):
            with self.assertRaises(subprocess.CalledProcessError):
                prepare_video(self.original, self.state)
        self.assertEqual(self.original.read_bytes(), b"original")
        self.assertEqual(list((self.state / "video-cache").iterdir()), [])

    def test_cancellation_stops_probe_promptly(self):
        import sys
        import time

        probe = self.original.parent / "ffprobe"
        marker = self.original.parent / "probe-started"
        probe.write_text("#!/bin/sh\ntouch \"$PROBE_MARKER\"\nsleep 30\n")
        probe.chmod(0o755)
        script = ("from pathlib import Path; import sys; "
                  "from core.wallpaper.video import prepare_video; "
                  "prepare_video(sys.argv[1], Path(sys.argv[2]))")
        env = dict(os.environ, PATH=str(probe.parent) + os.pathsep + os.environ.get("PATH", ""),
                   PROBE_MARKER=str(marker))
        process = subprocess.Popen([sys.executable, "-c", script, str(self.original), str(self.state)],
                                   env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                   start_new_session=True)
        try:
            deadline = time.monotonic() + 5
            while not marker.exists() and time.monotonic() < deadline and process.poll() is None:
                time.sleep(0.05)
            self.assertTrue(marker.exists(), "ffprobe did not start")
            process.send_signal(signal.SIGTERM)
            stdout, stderr = process.communicate(timeout=4)
            self.assertIn(b"ConversionCancelled", stderr)
            self.assertNotEqual(process.returncode, 0)
            self.assertEqual(list((self.state / "video-cache").iterdir()), [])
        finally:
            if process.poll() is None:
                os.killpg(process.pid, signal.SIGKILL)
                process.communicate(timeout=5)

    def test_video_is_unchanged_without_settings(self):
        self.assertEqual(prepare_video("/not/read", Path("/nonexistent/steam-wallpaper-test")), "/not/read")


class VideoCacheTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        root = Path(self.tmp.name)
        self.state = root / "state"
        self.state.mkdir()
        self.cache = self.state / "video-cache"
        self.cache.mkdir()
        background = patch("core.wallpaper.cache.current_background", return_value=root / "background")
        self.background = background.start()
        self.addCleanup(background.stop)

    def add(self, name, size):
        path = self.cache / name
        path.write_bytes(b"x" * size)
        return path

    def test_cache_info_counts_files_and_active_copy(self):
        active = self.add("active.mp4", 10)
        self.add("other.mp4", 20)
        (self.state / "playback.json").write_text(json.dumps({"target": str(active)}))
        info = cache_info(self.state)
        self.assertEqual(info["bytes"], 30)
        self.assertEqual(info["files"], 2)
        self.assertEqual(info["activeBytes"], 10)
        self.assertEqual(info["activeFiles"], 1)
        self.assertEqual(info["active"], str(active))

    def test_clean_cache_keeps_active_copy_and_removes_others(self):
        active = self.add("active.mp4", 10)
        self.add("other.mp4", 20)
        self.add("video-partial.mp4", 7)
        (self.state / "playback.json").write_text(json.dumps({"target": str(active)}))
        info = clean_cache(self.state)
        self.assertEqual([path.name for path in self.cache.iterdir()], ["active.mp4"])
        self.assertEqual(info["freedBytes"], 27)
        self.assertEqual(info["freedFiles"], 2)
        self.assertEqual(info["bytes"], 10)

    def test_clean_cache_preserves_previous_background_for_toggle(self):
        active = self.add("active.mp4", 10)
        previous = self.add("previous.mp4", 20)
        unused = self.add("unused.mp4", 30)
        (self.state / "playback.json").write_text(json.dumps({
            "target": str(active), "restore": str(previous)
        }))
        self.background.return_value = active

        info = clean_cache(self.state)

        self.assertTrue(active.exists())
        self.assertTrue(previous.exists())
        self.assertFalse(unused.exists())
        self.assertEqual(info["freedBytes"], 30)

    def test_current_background_protects_active_copy_without_playback_state(self):
        active = self.add("active.mp4", 12)
        self.add("other.mp4", 8)
        self.background.return_value = active
        info = clean_cache(self.state)
        self.assertTrue(active.exists())
        self.assertEqual(info["freedBytes"], 8)

    def test_clean_cache_without_cache_returns_zeros(self):
        self.cache.rmdir()
        info = clean_cache(self.state)
        self.assertEqual(info["bytes"], 0)
        self.assertEqual(info["files"], 0)
        self.assertEqual(info["freedBytes"], 0)
        self.assertEqual(info["freedFiles"], 0)

    def test_invalid_playback_state_is_ignored(self):
        self.add("first.mp4", 10)
        self.add("second.mp4", 20)
        (self.state / "playback.json").write_text("{broken")
        info = clean_cache(self.state)
        self.assertEqual(list(self.cache.iterdir()), [])
        self.assertEqual(info["freedFiles"], 2)

    def test_limit_protects_imported_copy_and_skips_unlimited_cache(self):
        source = self.add("a" * 64 + ".mp4", 1)
        with source.open("r+b") as file:
            file.truncate(513 * 1024 * 1024)
        folder = self.state / "videos"
        folder.mkdir()
        (folder / "local-demo.json").write_text(json.dumps({"file": str(source)}))
        stale = self.add("b" * 64 + ".mp4", 10)
        enforce_cache_limit(self.state)
        self.assertTrue(stale.exists())
        info = set_cache_limit(self.state, "512")
        self.assertEqual(info["files"], 1)
        self.assertTrue(source.exists())
        self.assertFalse(stale.exists())
        self.assertEqual(clean_cache(self.state)["freedFiles"], 0)
        self.assertTrue(source.exists())

    def test_clean_cache_reports_busy_state(self):
        self.add("other.mp4", 5)
        lock = (self.state / "lock").open("w")
        self.addCleanup(lock.close)
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        with self.assertRaises(CacheBusy):
            clean_cache(self.state)
        self.assertTrue((self.cache / "other.mp4").exists())


@unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"), "ffmpeg and ffprobe required")
class RealVideoPreparationTests(unittest.TestCase):
    def test_video_is_scaled_capped_and_reused(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            original = root / "original.mp4"
            subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "testsrc2=size=320x240:rate=30",
                            "-t", "1", "-c:v", "libx264", "-y", str(original)], check=True)
            state = root / "state"
            state.mkdir()
            (state / "render-settings.json").write_text(json.dumps({"fps": 15, "quality": "half"}))
            with patch("core.wallpaper.video.emit"):
                target = Path(prepare_video(original, state))
                info = json.loads(subprocess.check_output(["ffprobe", "-v", "error", "-select_streams", "v:0",
                                                           "-show_entries", "stream=width,height,avg_frame_rate",
                                                           "-of", "json", str(target)]))["streams"][0]
                self.assertEqual((info["width"], info["height"], info["avg_frame_rate"]), (160, 120, "15/1"))
                self.assertNotEqual(target, original)
                self.assertEqual(prepare_video(original, state), str(target))
            self.assertTrue(original.exists())


if __name__ == "__main__":
    unittest.main()
