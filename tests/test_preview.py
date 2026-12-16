import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path


RUNNER = Path("/usr/lib/qt6/bin/qmltestrunner")


def run_qml_test(directory, filename):
    return subprocess.run([RUNNER, "-input", filename], cwd=directory,
                          env={**os.environ, "QT_QPA_PLATFORM": "offscreen",
                               "QT_QUICK_BACKEND": "software"},
                          capture_output=True, text=True, timeout=25)


@unittest.skipUnless(RUNNER.exists(), "Qt 6 Quick Test required")
class WidgetTests(unittest.TestCase):
    def test_download_queue(self):
        result = run_qml_test(Path(__file__).resolve().parent, "tst_download_queue.qml")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    @unittest.skipUnless(shutil.which("ffmpeg"), "FFmpeg required")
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
            result = run_qml_test(directory, "tst_preview.qml")
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
