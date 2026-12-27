import signal
from unittest.mock import patch

from core.wallpaper import benchmark, comparison, exports, local
from core.wallpaper.state import save_state
from test_playback_regressions import PlaybackCase


class ComparisonTests(PlaybackCase):
    def setUp(self):
        super().setUp()
        self.active_scene()
        self.initial = self.playback()
        self.stamp = benchmark.revision(self.player)
        (self.state / "optimized").mkdir()
        (self.state / "videos").mkdir()
        self.video, self.key = self.export("Recorded-333-720p-24fps-10s-medium.mp4")
        prepare = patch.object(comparison, "prepare_video", return_value=str(self.video))
        self.prepare = prepare.start()
        self.addCleanup(prepare.stop)
        delay = patch.object(comparison.time, "sleep")
        delay.start()
        self.addCleanup(delay.stop)

    def export(self, name):
        path = self.state / "optimized" / name
        path.write_bytes(b"recording")
        key = local.reference_id(path)
        self.items[key] = {"kind": "video", "file": str(path)}
        save_state(self.state / "videos" / (key + ".json"), {"file": str(path)})
        exports.remember(self.state, key, path.stat())
        return path, key

    def test_only_matching_unmodified_exports(self):
        _, cut = self.export("Trim-333-0-2000.mp4")
        _, loop = self.export("Loop-333-0-2000-500.mp4")
        _, embedded = self.export("Optimized-333-2.mp4")
        self.export("Recorded-3334.mp4")
        self.video.write_bytes(b"replaced")
        save_state(self.state / "names.json", {cut: "Short"})
        choices = comparison.versions(self.state, "333")
        self.assertEqual({v["value"]: v["label"] for v in choices},
                         {cut: "Short", loop: "Loop-333-0-2000-500", embedded: "Optimized-333-2"})
        self.assertIn("error", comparison.run(self.player, self.stamp, self.key))
        self.prepare.assert_not_called()

    def test_compare_restores_scene_and_history(self):
        def sample(cancelled):
            self.assertFalse(cancelled())
            self.assertEqual(self.current, str(self.video))
            self.assertTrue(self.fake.suspended)
            return {"rows": [1]}
        with patch.object(benchmark, "run", side_effect=sample):
            self.assertEqual(comparison.run(self.player, self.stamp, self.key), {"rows": [1]})
        self.assertEqual(self.player.active(), "333")
        self.assertEqual(self.playback(), self.initial)
        self.assertEqual(self.scene_starts[-1][-1], self.initial["scene"])
        self.assertFalse(self.fake.suspended)

    def test_cancel_restores_scene(self):
        def cancel(cancelled):
            signal.raise_signal(signal.SIGTERM)
            self.assertTrue(cancelled())
            return {"error": "benchChanged"}
        with patch.object(benchmark, "run", side_effect=cancel):
            self.assertIn("error", comparison.run(self.player, self.stamp, self.key))
        self.assertEqual(self.player.active(), "333")

    def test_failed_sampling_restores_scene(self):
        with patch.object(benchmark, "run", side_effect=OSError), self.assertRaises(OSError):
            comparison.run(self.player, self.stamp, self.key)
        self.assertEqual(self.player.active(), "333")

    def test_manual_background_wins(self):
        other = self.root / "manual.jpg"
        other.touch()
        def change(cancelled):
            self.set_background(other)
            return {"error": "benchChanged"}
        with patch.object(benchmark, "run", side_effect=change):
            self.assertIn("error", comparison.run(self.player, self.stamp, self.key))
        self.assertEqual(self.current, str(other))
        self.assertFalse(self.fake.suspended)
