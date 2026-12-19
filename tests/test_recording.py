import io
import os
import shutil
import signal
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stderr
from pathlib import Path
from unittest.mock import patch

from core.wallpaper import local, optimize, trim


class RecordingTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        self.folder = self.root / "optimized"
        self.item = {"dir": str(self.root), "workshopId": "123"}
        self.renderer = self.root / "renderer"

    def script(self, path, body):
        path.write_text(f"#!{sys.executable}\nimport os, sys, time\nfrom pathlib import Path\n" + body)
        path.chmod(0o700)

    def capture(self):
        with redirect_stderr(io.StringIO()):
            return optimize.record_scene(self.root, self.item, (str(self.renderer), "assets"))

    @unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"), "FFmpeg needed")
    def test_record_twice_then_trim_twice(self):
        subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "color=blue:s=64x48",
                        "-frames:v", "1", str(self.root / "sample.bmp")], check=True)
        self.script(self.renderer, """
for i in range(int(sys.argv[sys.argv.index('--screenshot-count') + 1])):
    os.link(Path(sys.argv[-1]) / 'sample.bmp', f'frame{i:04d}.bmp')
""")
        first = self.capture()
        second = self.capture()
        self.assertNotEqual(first, second)
        self.assertTrue(trim.edit(self.root, second, []).startswith("data:image/jpeg;base64,"))
        with self.assertRaises(ValueError):
            trim.edit(self.root, second, [500, 600])
        cuts = [trim.edit(self.root, second, [250, 1250]) for _ in range(2)]
        self.assertNotEqual(*cuts)
        self.assertEqual(len(local.items(self.root)), 4)
        for key in cuts:
            duration = subprocess.check_output(["ffprobe", "-v", "error", "-show_entries",
                "format=duration", "-of", "csv=p=0", local.items(self.root, key)[0]["file"]])
            self.assertAlmostEqual(float(duration), 1, places=1)

    def test_loop_rejects_short_ranges_and_invalid_options(self):
        for args in [(0, 1499, 500, 30), (0, 5000, 123, 30), (0, 5000, 250, 0)]:
            with self.assertRaises(ValueError):
                trim.loop_filter(*args)

    @unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"), "FFmpeg needed")
    def test_crossfade_wraps_on_adjacent_frames_and_keeps_original(self):
        self.folder.mkdir()
        for fps, fade, start in [(24, 250, 0), (30, 500, 250), (60, 1000, 0)]:
            with self.subTest(fps=fps):
                source = self.folder / f"Recorded-{fps}.mp4"
                subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i",
                                f"color=black:s=64x48:r={fps}:d=3,geq=lum='16+60*T':cb=128:cr=128",
                                "-c:v", "libx264", str(source)], check=True)
                original = source.read_bytes()
                key = local.import_video(self.root, str(source))
                loop = trim.edit(self.root, key, [start, 3000, fade])
                self.assertEqual(source.read_bytes(), original)
                path = local.items(self.root, loop)[0]["file"]
                pixels = subprocess.check_output(["ffmpeg", "-v", "error", "-i", path, "-vf",
                    "scale=1:1", "-pix_fmt", "gray", "-f", "rawvideo", "-"])
                self.assertEqual(len(pixels), 3 * fps - round(start * fps / 1000) - round(fade * fps / 1000))
                self.assertGreater(max(pixels) - min(pixels), 70)
                self.assertLessEqual(abs(pixels[-1] - pixels[0]), 6)
                self.assertLess(max(abs(a - b) for a, b in zip(pixels, pixels[1:])), 55)

    def test_failed_import_leaves_no_output(self):
        def fake(folder, *args):
            (folder / "output.mp4").write_bytes(b"partial")
        with patch.object(optimize, "capture_frames", fake), \
                patch.object(local, "import_video", side_effect=OSError("disk full")):
            with self.assertRaises(OSError):
                self.capture()
        self.assertEqual(list(self.folder.iterdir()), [])

    def blocked(self, cancel=False):
        self.script(self.root / "ffmpeg", """
Path('../encoder.pid').write_text(str(os.getpid()))
time.sleep(6)
""")
        self.script(self.renderer, """
Path('../renderer.pid').write_text(str(os.getpid()))
Path('frame0000.bmp').write_bytes(bytes(1024 * 1024))
Path('frame0001.bmp').touch()
while not Path('../encoder.pid').exists():
    time.sleep(.01)
if os.getenv('CANCEL') == 'yes':
    time.sleep(.1)
    os.kill(os.getppid(), 15)
time.sleep(6)
""")
        with patch.dict(os.environ, PATH=str(self.root), CANCEL="yes" if cancel else "no"), \
                patch.object(optimize, "CAPTURE_TIMEOUT", 1):
            self.capture()

    def check_cleanup(self):
        for name in ("renderer", "encoder"):
            pid = self.folder / (name + ".pid")
            with self.assertRaises(ProcessLookupError):
                os.kill(int(pid.read_text()), 0)
            pid.unlink()
        self.assertEqual(list(self.folder.iterdir()), [])

    def test_unresponsive_encoder(self):
        with self.assertRaises(TimeoutError):
            self.blocked()
        self.check_cleanup()

    def test_cancel_during_pipe_write(self):
        def cancel(signum, frame):
            raise SystemExit(11)
        previous = signal.signal(signal.SIGTERM, cancel)
        try:
            with self.assertRaises(SystemExit) as result:
                self.blocked(cancel=True)
            self.assertEqual(result.exception.code, 11)
        finally:
            signal.signal(signal.SIGTERM, previous)
        self.check_cleanup()

    def test_low_disk_space(self):
        self.script(self.renderer, "time.sleep(6)")
        self.script(self.root / "ffmpeg", "time.sleep(6)")
        with patch.dict(os.environ, PATH=str(self.root)), patch.object(shutil, "disk_usage") as usage:
            usage.return_value.free = 0
            with self.assertRaisesRegex(OSError, "Insufficient space"):
                self.capture()
        self.assertEqual(list(self.folder.iterdir()), [])

    def test_renderer_never_writes_frames(self):
        self.script(self.renderer, "time.sleep(6)")
        self.script(self.root / "ffmpeg", "time.sleep(6)")
        with patch.dict(os.environ, PATH=str(self.root)), patch.object(optimize, "FRAME_TIMEOUT", .2):
            with self.assertRaises(TimeoutError):
                self.capture()
        self.assertEqual(list(self.folder.iterdir()), [])

    def test_existing_file_and_symlink_are_untouched(self):
        original = self.root / "Optimized-123.mp4"
        original.write_bytes(b"first")
        alias = self.root / "Optimized-123-2.mp4"
        alias.symlink_to(original)
        output = self.root / "output.mp4"
        output.write_bytes(b"new")
        with patch.object(local, "import_video", side_effect=lambda state, path: Path(path)):
            result = local.import_generated(self.root, output, original)
        self.assertEqual(result.name, "Optimized-123-3.mp4")
        self.assertEqual(result.read_bytes(), b"new")
        self.assertTrue(alias.is_symlink())
        self.assertEqual(original.read_bytes(), b"first")
