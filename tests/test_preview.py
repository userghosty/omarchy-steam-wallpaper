import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path


RUNNER = Path("/usr/lib/qt6/bin/qmltestrunner")


@unittest.skipUnless(RUNNER.exists() and shutil.which("ffmpeg"), "Qt 6 Quick Test and FFmpeg required")
class PreviewTests(unittest.TestCase):
    def test_video_hover(self):
        tests = Path(__file__).resolve().parent
        with tempfile.TemporaryDirectory() as tmp:
            directory = Path(tmp) / "tests"
            directory.mkdir()
            (directory.parent / "ui").symlink_to(tests.parent / "ui", target_is_directory=True)
            shutil.copy(tests / "tst_preview.qml", directory)
            subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i",
                            "testsrc2=size=128x96:rate=15", "-t", "2", "sample.mp4"],
                           cwd=directory, check=True, timeout=15)
            subprocess.run(["ffmpeg", "-v", "error", "-i", "sample.mp4", "-frames:v", "6",
                            "preview.gif"], cwd=directory, check=True, timeout=15)
            result = subprocess.run([RUNNER, "-input", "tst_preview.qml"], cwd=directory,
                                    env={**os.environ, "QT_QPA_PLATFORM": "offscreen",
                                         "QT_QUICK_BACKEND": "software"},
                                    capture_output=True, text=True, timeout=25)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
