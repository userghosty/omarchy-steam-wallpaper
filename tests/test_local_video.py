import json
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from core.wallpaper import local, video
from core.wallpaper.playback import Wallpaper
from fake_desktop import FakeDesktop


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
        fake = FakeDesktop()
        player = Wallpaper({}, desktop=fake)
        player.state = self.state
        player.playback = self.state / "playback.json"
        player.background = self.root / "original.jpg"
        player.background.touch()
        fake.set_media(str(player.background.resolve()))
        for name in ("poll_interval", "video_timeout", "transition_timeout",
                     "layer_timeout", "reconcile_timeout", "background_timeout"):
            setattr(player, name, 0)

        def set_background(path):
            resolved = str(Path(path).resolve())
            player.background = Path(resolved)
            fake.set_media(resolved)

        player.set_background = set_background
        player.scene_active = lambda: fake.scene_service
        player.stop_scene = lambda: fake.stop_scene()
        with patch("core.wallpaper.playback.prepare_video", return_value=str(source)) as prepare:
            self.assertEqual(player.run("next-favorite"), 0)
            prepare.assert_called_once_with(str(source), self.state, personal=True, settings={})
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

    def test_replaced_import_is_rejected_before_switching(self):
        source = self.video("mp4")
        key = local.import_video(self.state, str(source))
        (self.state / "favorites.json").write_text(json.dumps([key]))
        fake = FakeDesktop()
        player = Wallpaper({}, desktop=fake)
        player.state = self.state
        player.playback = self.state / "playback.json"
        original = self.root / "original.jpg"
        original.touch()
        player.current = lambda: str(original)
        for name in ("poll_interval", "video_timeout", "transition_timeout",
                     "layer_timeout", "reconcile_timeout", "background_timeout"):
            setattr(player, name, 0)
        source.write_bytes(b"not a video")
        with patch.object(player, "set_background") as switch, patch.object(player, "stop_scene") as stop:
            for action in ("apply", "next-favorite", "random-favorite"):
                with self.subTest(action=action), self.assertRaises((ValueError, subprocess.CalledProcessError)):
                    player.run(action, key)
            switch.assert_not_called()
            stop.assert_not_called()
        self.assertFalse(player.playback.exists())
        with patch.object(player, "set_background") as switch:
            with self.assertRaises((ValueError, subprocess.CalledProcessError)):
                player.restore_previous(str(source), key, "video")
            switch.assert_not_called()

    @unittest.skipUnless(shutil.which("ffprobe"), "FFprobe required")
    def test_restricted_probe_and_conversion_for_personal_video(self):
        for extension in ("mp4", "webm", "mkv"):
            source = self.video(extension)
            for convert in (False, True):
                with self.subTest(extension=extension, convert=convert):
                    state = self.root / str(convert)
                    state.mkdir(exist_ok=True)
                    if convert:
                        (state / "render-settings.json").write_text('{"quality":"half","fps":15}')
                    with patch.object(video, "run_probe", wraps=video.run_probe) as probe, \
                         patch.object(video, "run_ffmpeg", wraps=video.run_ffmpeg) as encode, \
                         patch.object(video, "emit"):
                        target = video.prepare_video(source, state, personal=True)
                        self.assertEqual(video.prepare_video(source, state, personal=True), target)
                    self.assertNotEqual(Path(target), source)
                    self.assertTrue(Path(target).stat().st_size)
                    for call in (probe, encode):
                        call.assert_called_once()
                        command = call.call_args.args[0]
                        inputs = command[:command.index(str(source))]
                        self.assertEqual(inputs[inputs.index("-protocol_whitelist") + 1], "file")
                        self.assertEqual(inputs[inputs.index("-format_whitelist") + 1], "mov,matroska,webm")

    @unittest.skipUnless(shutil.which("ffprobe"), "FFprobe required")
    def test_valid_but_disallowed_replacement_is_rejected(self):
        source = self.video("mp4")
        local.import_video(self.state, str(source))
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i",
                        "color=red:s=128x96:d=1", "-f", "avi", str(source)], check=True)
        for convert in (False, True):
            if convert:
                (self.state / "render-settings.json").write_text('{"quality":"half","fps":15}')
            with self.assertRaises(subprocess.CalledProcessError):
                video.prepare_video(source, self.state, personal=True)
        self.assertFalse(any((self.state / "video-cache").iterdir()))

    def test_invalid_input(self):
        source = self.root / "broken.mp4"
        source.write_bytes(b"invalid video")
        with self.assertRaises((ValueError, subprocess.CalledProcessError)):
            local.import_video(self.state, str(source))
        with self.assertRaises(ValueError):
            local.remove_video(self.state, "../other")
        self.assertEqual(local.items(self.state), [])
