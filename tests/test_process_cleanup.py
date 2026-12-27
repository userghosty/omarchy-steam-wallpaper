import subprocess
import sys
import unittest
from unittest.mock import patch

from core.wallpaper import video


class ProcessCleanupTests(unittest.TestCase):
    def setUp(self):
        self.context = {"process": None, "cancelled": False}
        self.sleeper = [sys.executable, "-c", "import time; time.sleep(10)"]

    def child(self, **kwargs):
        process = subprocess.Popen(self.sleeper, start_new_session=True,
                                   stdout=subprocess.PIPE, **kwargs)
        self.addCleanup(process.__exit__, None, None, None)
        self.addCleanup(process.kill)
        return process

    def test_closed_progress_channel_reaps_encoder(self):
        child = self.child()
        with patch.object(video.subprocess, "Popen", return_value=child), \
                patch.object(video, "emit", side_effect=BrokenPipeError):
            with self.assertRaises(BrokenPipeError):
                video.run_ffmpeg(self.sleeper, 1, self.context)
        self.assertIsNotNone(child.poll())
        self.assertTrue(child.stdout.closed)
        self.assertIsNone(self.context["process"])

    def test_cancelled_probe_closes_both_pipes(self):
        child = self.child(stderr=subprocess.PIPE, text=True)
        self.context["cancelled"] = True
        with patch.object(video.subprocess, "Popen", return_value=child):
            with self.assertRaises(video.ConversionCancelled):
                video.run_probe(self.sleeper, self.context)
        self.assertIsNotNone(child.poll())
        self.assertTrue(child.stdout.closed and child.stderr.closed)

    def test_closed_stdout_does_not_bypass_stall_timeout(self):
        child = self.child()
        with patch.object(video.subprocess, "Popen", return_value=child), \
                patch.object(video, "emit"), patch.object(video.os, "read", return_value=b""), \
                patch.object(video.select, "select", return_value=([1], [], [])), \
                patch.object(video, "STALL_TIMEOUT", .1), patch.object(video, "MAX_CONVERSION_TIME", 1), \
                patch.object(child, "wait", wraps=child.wait) as wait:
            with self.assertRaises(TimeoutError):
                video.run_ffmpeg(self.sleeper, 1, self.context)
        self.assertLessEqual(wait.call_args_list[0].kwargs["timeout"], .1)
