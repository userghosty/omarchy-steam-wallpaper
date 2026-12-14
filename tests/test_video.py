import json
import os
import shutil
import signal
import subprocess
import tempfile
import unittest
from unittest.mock import patch
from pathlib import Path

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
        with patch("core.wallpaper.video.subprocess.run", return_value=probe_result()), \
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
        with patch("core.wallpaper.video.subprocess.run", return_value=probe_result(duration=None)), \
             patch("core.wallpaper.video.subprocess.Popen", return_value=process), \
             patch("core.wallpaper.video.emit", side_effect=lambda event, value: events.append((event, value))), \
             patch("core.wallpaper.video.os.killpg"):
            prepare_video(self.original, self.state)
        self.assertIn(("progress", "unknown"), events)

    def test_stalled_conversion_is_stopped_and_partial_file_removed(self):
        process = FakeProcess()
        with patch("core.wallpaper.video.STALL_TIMEOUT", 0.01), \
             patch("core.wallpaper.video.select.select", return_value=([], [], [])), \
             patch("core.wallpaper.video.subprocess.run", return_value=probe_result()), \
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
             patch("core.wallpaper.video.subprocess.run", return_value=probe_result()), \
             patch("core.wallpaper.video.subprocess.Popen", side_effect=start_process), \
             patch("core.wallpaper.video.emit"), \
             patch("core.wallpaper.video.os.killpg") as kill:
            with self.assertRaises(ConversionCancelled):
                prepare_video(self.original, self.state)
        kill.assert_called()
        self.assertEqual(list((self.state / "video-cache").iterdir()), [])

    def test_failed_conversion_keeps_original_and_cleans_partial_file(self):
        process = FakeProcess(b"progress=end\n", code=1)
        with patch("core.wallpaper.video.subprocess.run", return_value=probe_result()), \
             patch("core.wallpaper.video.subprocess.Popen", return_value=process), \
             patch("core.wallpaper.video.emit"), \
             patch("core.wallpaper.video.os.killpg"):
            with self.assertRaises(subprocess.CalledProcessError):
                prepare_video(self.original, self.state)
        self.assertEqual(self.original.read_bytes(), b"original")
        self.assertEqual(list((self.state / "video-cache").iterdir()), [])

    def test_video_is_unchanged_without_settings(self):
        self.assertEqual(prepare_video("/not/read", Path("/nonexistent/steam-wallpaper-test")), "/not/read")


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
