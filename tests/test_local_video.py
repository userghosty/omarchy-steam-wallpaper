import json
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from core.wallpaper import local
from core.wallpaper.playback import Wallpaper


@unittest.skipUnless(shutil.which("ffmpeg"), "FFmpeg required")
class LocalVideoTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.state = self.root / "state"

    def video(self, extension):
        source = self.root / ("Ночь #1 50%." + extension)
        subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i",
                        "testsrc2=size=128x96:rate=5", "-t", "1", str(source)], check=True)
        return source

    def test_import_formats_no_duplicates_remove_keeps_original(self):
        for extension in ("mp4", "webm", "mkv"):
            with self.subTest(extension=extension):
                source = self.video(extension)
                original = source.read_bytes()
                key = local.import_video(self.state, source.as_uri())
                self.assertEqual(local.import_video(self.state, str(source)), key)
                row, = local.items(self.state)
                self.assertEqual(row["file"], str(source))
                self.assertTrue(Path(row["thumb"]).read_bytes().startswith(b"\xff\xd8"))
                local.remove_video(self.state, key)
                self.assertEqual(local.items(self.state), [])
                self.assertFalse(Path(row["thumb"]).exists())
                self.assertEqual(source.read_bytes(), original)

    def test_favorite_history_and_missing_video(self):
        source = self.video("mp4")
        key = local.import_video(self.state, str(source))
        (self.state / "favorites.json").write_text(json.dumps([key]))
        player = Wallpaper({})
        player.state = self.state
        player.playback = self.state / "playback.json"
        player.background = self.root / "original.jpg"
        player.background.touch()
        player.set_background = lambda path: setattr(player, "background", Path(path))
        player.stop_scene = lambda: None
        with patch("core.wallpaper.playback.prepare_video", return_value=str(source)) as prepare:
            self.assertEqual(player.run("next-favorite"), 0)
            prepare.assert_called_once_with(str(source), self.state)
        self.assertEqual(player.active(), key)
        self.assertEqual(player.read_playback()["history"], [key])
        with patch.object(local, "current_background", return_value=source):
            with self.assertRaises(ValueError):
                local.remove_video(self.state, key)
        self.assertEqual(player.run("toggle"), 0)
        source.rename(self.root / "moved.mp4")
        self.assertTrue(local.items(self.state)[0]["missing"])
        self.assertEqual(player.run("random-favorite"), 13)
        local.remove_video(self.state, key)
        self.assertEqual(player.read_playback(), {"history": []})
        self.assertEqual(json.loads((self.state / "favorites.json").read_text()), [])

    def test_invalid_input(self):
        source = self.root / "broken.mp4"
        source.write_bytes(b"invalid video")
        with self.assertRaises((ValueError, subprocess.CalledProcessError)):
            local.import_video(self.state, str(source))
        with self.assertRaises(ValueError):
            local.remove_video(self.state, "../other")
        self.assertEqual(local.items(self.state), [])
