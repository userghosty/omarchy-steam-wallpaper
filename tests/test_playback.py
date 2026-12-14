import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from core.wallpaper import playback as backend


class PlaybackTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.original = self.root / "original.jpg"
        self.video = self.root / "video.mp4"
        self.original.touch()
        self.video.touch()
        self.current = str(self.original)
        self.wallpaper = backend.Wallpaper({})
        self.wallpaper.state = self.root / "state"
        self.wallpaper.playback = self.wallpaper.state / "playback.json"
        self.wallpaper.current = lambda: self.current
        self.wallpaper.set_background = lambda path: setattr(self, "current", str(path))
        self.wallpaper.stop_scene = lambda: None
        self.wallpaper.item = lambda item_id: {"kind": "video", "file": str(self.video)}

    def test_apply_and_toggle_restore_original(self):
        self.assertEqual(self.wallpaper.run("apply", "123"), 0)
        self.assertEqual(self.current, str(self.video))
        self.assertEqual(self.wallpaper.run("toggle"), 0)
        self.assertEqual(self.current, str(self.original))

    def test_video_conversion_failure_keeps_current_background(self):
        with patch('core.wallpaper.playback.prepare_video', side_effect=RuntimeError('conversion failed')), \
             patch.object(self.wallpaper, 'stop_scene') as stop:
            with self.assertRaisesRegex(RuntimeError, 'conversion failed'):
                self.wallpaper.run('apply', '123')
        self.assertEqual(self.current, str(self.original))
        stop.assert_not_called()

    def test_failed_state_commit_restores_background_and_old_state(self):
        self.wallpaper.state.mkdir()
        previous = {"id": "1", "kind": "video", "target": "unrelated", "restore": "old"}
        self.wallpaper.playback.write_text(json.dumps(previous))
        with patch("core.wallpaper.playback.os.replace", side_effect=OSError("disk error")):
            with self.assertRaises(OSError):
                self.wallpaper.run("apply", "123")
        self.assertEqual(self.current, str(self.original))
        self.assertEqual(json.loads(self.wallpaper.playback.read_text()), previous)

    def test_failed_new_scene_restarts_previous_scene(self):
        self.wallpaper.state.mkdir()
        previous = {"id": "1", "kind": "scene", "target": str(self.original), "restore": str(self.original)}
        self.wallpaper.playback.write_text(json.dumps(previous))
        self.wallpaper.active = lambda: "1"
        self.wallpaper.item = lambda item_id: {"kind": "scene", "dir": f"/scene/{item_id}"}
        self.wallpaper.scene_tools = lambda: ("renderer", "assets")
        self.wallpaper.validate_scene_options = lambda renderer: None
        with patch.object(self.wallpaper, "start_scene", side_effect=[RuntimeError("startup failed"), None]) as start:
            with self.assertRaises(RuntimeError):
                self.wallpaper.run("apply", "2")
        self.assertEqual(start.call_count, 2)
        self.assertEqual(start.call_args.args[0], "/scene/1")
        self.assertEqual(self.current, str(self.original))
        self.assertEqual(json.loads(self.wallpaper.playback.read_text()), previous)

    def test_external_background_change_stops_scene(self):
        self.wallpaper.state.mkdir()
        previous = {"id": "1", "kind": "scene", "target": "/previous.jpg", "restore": str(self.original)}
        self.wallpaper.playback.write_text(json.dumps(previous))
        with patch.object(self.wallpaper, "stop_scene") as stop:
            self.assertEqual(self.wallpaper.run("status"), 0)
        stop.assert_called_once()


if __name__ == "__main__":
    unittest.main()
