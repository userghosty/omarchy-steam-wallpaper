import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from core.wallpaper.fullscreen import fullscreen_visible, sync
from core.wallpaper.state import save_state


class FullscreenTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.player = Mock(state=Path(temp.name))
        self.current = "original.mp4"
        self.player.current.side_effect = lambda: self.current
        self.player.set_background.side_effect = lambda path: setattr(self, "current", str(path))
        self.player.activate_static.side_effect = lambda path: setattr(self, "current", str(path))
        self.player.activate_video.side_effect = lambda path: setattr(self, "current", str(path))
        self.player.restore_target.side_effect = lambda path: path
        self.state = {"target": self.current, "kind": "video", "id": "123"}
        self.player.read_playback.return_value = self.state
        save_state(self.player.state / "scene-options.json", {"fullscreen": "game"})
        for name in ("video_frame", "release_parked_renderer"):
            mock = patch("core.wallpaper.fullscreen." + name)
            self.addCleanup(mock.stop)
            setattr(self, name, mock.start())
        self.video_frame.side_effect = lambda source, dest: dest.touch()

    def test_video_returns_after_fullscreen_and_repeated_events(self):
        sync(self.player, True)
        self.assertTrue(self.current.endswith("game-frame.png"))
        sync(self.player, True)
        self.video_frame.assert_called_once()
        sync(self.player, False)
        self.assertEqual(self.current, "original.mp4")
        self.assertFalse((self.player.state / "fullscreen.json").exists())

    def test_manual_background_change_wins(self):
        sync(self.player, True)
        self.current = "other.jpg"
        sync(self.player, False)
        self.assertEqual(self.current, "other.jpg")

    def test_scene_resumes_with_saved_settings(self):
        self.current = "desktop.jpg"
        self.state.update(kind="scene", target=self.current, scene={"options": {"fullscreen": "game"}})
        (self.player.state / "scene-frame.png").touch()
        sync(self.player, True)
        self.player.stop_scene.assert_called_once()
        sync(self.player, False)
        self.player.restore_previous.assert_called_once_with(
            "desktop.jpg", "123", "scene", self.player.previous_scene_config.return_value)

    def test_native_pause_does_not_replace_video(self):
        save_state(self.player.state / "scene-options.json", {"fullscreen": "pause"})
        sync(self.player, True)
        self.player.set_background.assert_not_called()
        self.release_parked_renderer.assert_not_called()

    def test_only_visible_fullscreen_windows_trigger(self):
        for workspace, mode, expected in [(1, 2, True), (2, 2, False), (1, 1, False)]:
            data = [[{"activeWorkspace": {"id": 1}}],
                    [{"workspace": {"id": workspace}, "fullscreen": mode, "mapped": True}]]
            with patch("subprocess.check_output", side_effect=list(map(json.dumps, data))):
                self.assertEqual(fullscreen_visible(), expected)
