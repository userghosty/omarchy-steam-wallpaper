"""Regression cases for interrupted playback and download transactions."""

import os
import signal
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

from core.wallpaper import local
from core.wallpaper.playback import Wallpaper
from core.wallpaper.state import save_state


class AuditTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        env = patch.dict(os.environ, HOME=temp.name, XDG_STATE_HOME=temp.name,
                         XDG_CONFIG_HOME=temp.name, LWM_DESKTOP="hyprland",
                         HYPRLAND_INSTANCE_SIGNATURE="audit", WAYLAND_DISPLAY="wayland-test")
        env.start()
        self.addCleanup(env.stop)
        self.player = Wallpaper({})
        self.state = self.player.state
        self.state.mkdir()

    def test_dead_video_service_does_not_block_removal(self):
        source = self.root / "sample.mp4"
        source.touch()
        key = local.reference_id(source)
        (self.state / "videos").mkdir()
        save_state(self.state / "videos" / (key + ".json"), {"file": str(source)})
        self.player.background.symlink_to(source)
        saved = {"target": str(source), "id": key, "session": self.player.desktop.session, "kind": "video"}
        save_state(self.player.playback, saved)
        with patch("core.hyprland.active", return_value=True):
            with self.assertRaises(ValueError):
                local.remove_video(self.state, key)
        with patch("core.hyprland.active", return_value=False):
            local.remove_video(self.state, key)
        self.assertTrue(source.exists())
        self.assertFalse(self.player.background.is_symlink())

    def test_toggle_releases_interrupted_first_apply(self):
        with patch.object(self.player.desktop, "media_active", return_value=True), \
             patch.object(self.player.desktop, "stop_media") as stop, \
             patch.object(self.player, "scene_active", return_value=False):
            self.assertEqual(self.player.run("toggle"), 0)
            stop.assert_called_once_with(self.player)

    def test_bad_fullscreen_data_does_not_emit_tracebacks(self):
        save_state(self.state / "fullscreen.json", ["bad"])
        result = subprocess.run([sys.executable, "plugin.py", "toggle"],
                                cwd=Path(__file__).resolve().parents[1], capture_output=True)
        self.assertNotEqual(result.returncode, 0)
        self.assertNotIn(b"Traceback", result.stderr)

    def test_removing_an_old_video_does_not_cancel_gaming_resume(self):
        from core.wallpaper.fullscreen import sync
        old = local.reference_id(self.root / "old.mp4")
        (self.state / "videos").mkdir()
        save_state(self.state / "videos" / (old + ".json"), {"file": str(self.root / "old.mp4")})
        state = {"id": "123", "kind": "video", "target": str(self.root / "new.mp4"),
                 "generation": "current", "history": ["123", old]}
        save_state(self.player.playback, state)
        save_state(self.state / "fullscreen.json", {"playback": state, "mode": "game", "poster": "frame.png"})
        local.remove_video(self.state, old)
        with patch.object(self.player, "current", return_value="frame.png"), \
             patch.object(self.player, "set_background") as restore:
            sync(self.player, False)
            restore.assert_called_once_with(state["target"])

    def test_same_id_with_a_new_generation_does_not_restore_stale_poster(self):
        from core.wallpaper.fullscreen import sync
        state = {"id": "123", "kind": "video", "target": "clip.mp4", "generation": "new"}
        save_state(self.player.playback, state)
        save_state(self.state / "fullscreen.json", {
            "playback": dict(state, generation="old"), "mode": "game", "poster": "frame.png",
        })
        with patch.object(self.player, "current", return_value="frame.png"), \
             patch.object(self.player, "set_background") as restore:
            sync(self.player, False)
            restore.assert_not_called()
