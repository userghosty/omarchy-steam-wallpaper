import json
from unittest.mock import patch

from core.wallpaper import benchmark, render_settings
from core.wallpaper.state import save_state
from test_playback_regressions import PlaybackCase


class RenderSettingsTests(PlaybackCase):
    def test_scene_preset_survives_switch_and_reset_restores_globals(self):
        self.add_scene("333")
        self.add_scene("444")
        render_settings.update(self.state, "333", ["60", "half"])
        self.assertEqual(self.player.run("apply", "333"), 0)
        expected = dict(self.current_config, fps=60, quality="half")
        self.assertEqual(self.scene_starts[-1][-1], expected)
        self.assertEqual(self.player.run("apply", "444"), 0)
        self.assertEqual(self.scene_starts[-1][-1], self.current_config)
        self.assertEqual(self.player.run("apply", "333"), 0)
        self.assertEqual(self.scene_starts[-1][-1], expected)
        render_settings.update(self.state, "333", ["reset"])
        self.assertEqual(self.player.run("apply", "333"), 0)
        self.assertEqual(self.scene_starts[-1][-1], self.current_config)

    def test_trial_does_not_replace_preset(self):
        render_settings.update(self.state, "333", ["60", "half"])
        self.active_scene()
        self.assertEqual(benchmark.tune(self.player, benchmark.revision(self.player), ["30", "half"]), 0)
        self.assertEqual(self.playback()["scene"]["fps"], 30)
        self.assertEqual(self.player.run("apply", "333"), 0)
        self.assertEqual(self.playback()["scene"]["fps"], 60)

    def test_local_video_and_favorite_use_independent_settings(self):
        key = "local-" + "a" * 64
        video = self.add_video(key)
        self.add_video("111")
        render_settings.update(self.state, key, ["15", "quarter"])
        (self.state / "videos").mkdir()
        save_state(self.state / "videos" / (key + ".json"), {"file": str(video)})
        save_state(self.state / "favorites.json", [key])
        global_settings = {"fps": 60, "quality": "full"}
        save_state(self.state / "render-settings.json", global_settings)
        with patch("core.wallpaper.playback.prepare_video", return_value=str(video)) as prepare:
            self.assertEqual(self.player.run("next-favorite"), 0)
            self.assertEqual(prepare.call_args.kwargs["settings"], {"fps": 15, "quality": "quarter"})
            self.assertEqual(self.player.run("apply", "111"), 0)
            self.assertEqual(prepare.call_args.kwargs["settings"], global_settings)
            render_settings.update(self.state, key, ["reset"])
            self.assertEqual(self.player.run("apply", key), 0)
            self.assertEqual(prepare.call_args.kwargs["settings"], global_settings)
        self.assertEqual(json.loads((self.state / "render-settings.json").read_text()), global_settings)

    def test_invalid_changes_leave_existing_values_intact(self):
        render_settings.update(self.state, "333", ["30", "full"])
        for key, args in [("../333", ["reset"]), ("333", ["1", "full"]), ("333", ["60", "wrong"])]:
            with self.assertRaises(ValueError):
                render_settings.update(self.state, key, args)
        self.assertEqual(render_settings.get(self.state, "333"), {"fps": 30, "quality": "full"})
