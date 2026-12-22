from unittest.mock import patch

from core.errors import ExitCode
from core.wallpaper import automation, collections, playlist, schedule
from core.wallpaper.state import save_state
from test_playback_regressions import PlaybackCase


class AutomationTests(PlaybackCase):
    def test_manual_change_during_video_preparation_wins(self):
        self.add_video("123")
        manual = self.root / "manual.jpg"
        manual.write_bytes(b"still")
        original = self.current
        guard = automation.apply_guard(self.player, lambda: False)

        def prepare(*args, **kwargs):
            self.set_background(manual)
            return self.items["123"]["file"]

        with patch("core.wallpaper.playback.prepare_video", side_effect=prepare):
            self.assertEqual(self.player.apply("123", guard=guard), ExitCode.BUSY)
        self.assertEqual(self.current, str(manual))
        self.assertNotEqual(self.current, original)
        self.assertEqual(self.stop_calls, 0)

    def test_fullscreen_begins_during_video_preparation(self):
        self.add_video("123")
        guard = automation.apply_guard(self.player, lambda: True)
        self.assertEqual(self.player.apply("123", guard=guard), ExitCode.BUSY)
        self.assertEqual(self.current, str(self.original))
        self.assertEqual(self.stop_calls, 0)

    def test_backend_priority_even_when_ui_status_is_stale(self):
        self.add_scene("333")
        collections.update(self.state, ["create", "Test", "333"])
        playlist.settings(self.state, ["Test", "ordered", "5"])
        schedule.settings(self.state, ["on"])
        with patch.object(playlist, "fullscreen_visible", return_value=False):
            self.assertEqual(playlist.tick(self.player), 0)
        self.assertEqual(self.scene_starts, [])
        schedule.settings(self.state, ["set", "00:00", "wallpaper", "333"])
        save_state(self.state / "playback.json", {
            "id": "444", "target": self.current, "kind": "scene",
            "scene": {"layout": {"DP-1": "444"}}})
        with patch.object(schedule, "fullscreen_visible", return_value=False):
            self.assertEqual(schedule.tick(self.player), 0)
        self.assertEqual(self.scene_starts, [])

    def test_theme_generation_changes_before_activation(self):
        self.add_video("123")
        with patch("core.wallpaper.theme_bindings.current_theme", side_effect=[("night", "1"), ("day", "2")]):
            guard = automation.apply_guard(self.player, lambda: False)
            self.assertEqual(self.player.apply("123", guard=guard), ExitCode.BUSY)
        self.assertEqual(self.current, str(self.original))
        self.assertEqual(self.stop_calls, 0)
