
from core.wallpaper import monitor_layout
from test_playback_regressions import PlaybackCase


class MonitorLayoutTests(PlaybackCase):
    def test_layout_survives_recovery_and_normal_apply_clears_it(self):
        self.add_scene("333")
        self.add_scene("444")
        layout = {"DP-1": "333", "DP-2": "444"}
        self.fake.monitors = ["DP-1", "DP-2"]
        self.assertEqual(monitor_layout.apply(self.player, layout), 0)
        self.assertEqual(self.playback()["scene"]["layout"], layout)
        self.assertEqual(monitor_layout.settings(self.player)["layout"], layout)
        self.fake.monitors = ["DP-1"]
        self.player.refresh_status()
        self.assertEqual(self.playback()["layoutMonitors"], ["DP-1"])
        self.assertEqual(self.scene_starts[-1][-1]["layout"], layout)
        self.fake.monitors = ["DP-1", "DP-2"]
        self.player.refresh_status()
        self.assertEqual(self.playback()["layoutMonitors"], ["DP-1", "DP-2"])
        self.assertEqual(self.player.run("apply", "444"), 0)
        self.assertNotIn("layout", self.playback()["scene"])

    def test_rejects_missing_connected_assignment(self):
        self.add_scene("333")
        with self.assertRaises(ValueError):
            monitor_layout.apply(self.player, {"not-connected": "333"})
        self.assertFalse(self.playback())

    def test_disabled_service_rejects_scene_before_stopping_current_wallpaper(self):
        from core.wallpaper.desktop import BackgroundDisabled
        self.active_video("123")
        self.add_scene("333")
        self.fake.background_enabled = False
        with self.assertRaises(BackgroundDisabled):
            monitor_layout.apply(self.player, {"DP-1": "333"})
        self.assertEqual(self.player.active(), "123")
