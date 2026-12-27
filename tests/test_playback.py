import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from core.wallpaper import playback as backend
from fake_desktop import FakeDesktop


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
        self.fake = FakeDesktop()
        self.wallpaper = backend.Wallpaper({}, desktop=self.fake)
        self.wallpaper.state = self.root / "state"
        self.wallpaper.playback = self.wallpaper.state / "playback.json"
        self.wallpaper.current = lambda: self.current
        self.wallpaper.set_background = self.set_background
        self.wallpaper.scene_active = lambda: self.fake.scene_service
        self.wallpaper.stop_scene = self.stop_scene
        self.wallpaper.item = lambda item_id: {"kind": "video", "file": str(self.video)}
        for name in ("poll_interval", "video_timeout", "transition_timeout",
                     "layer_timeout", "reconcile_timeout", "background_timeout"):
            setattr(self.wallpaper, name, 0)

    def set_background(self, path):
        self.current = str(path)
        self.fake.set_media(self.current)

    def stop_scene(self):
        self.fake.stop_scene()

    def test_benchmark_trial_rejects_stale_results_and_restores_passthrough(self):
        from core.wallpaper import benchmark
        player = self.wallpaper
        player.run("apply", "123")
        stamp = benchmark.revision(player)
        settings = player.state / "render-settings.json"
        settings.write_text('{"fps": 60, "quality": "full"}')
        with patch.object(backend, "prepare_video", return_value=str(self.video)) as prepare:
            self.assertEqual(benchmark.tune(player, stamp, ["30", "half"]), 0)
            self.assertEqual(prepare.call_args.kwargs["settings"], {"fps": 30, "quality": "half"})
            self.assertEqual(player.read_playback()["beforeTune"], {})
            self.assertNotEqual(benchmark.tune(player, "stale", ["undo"]), 0)
            self.assertEqual(benchmark.tune(player, benchmark.revision(player), ["undo"]), 0)
            self.assertEqual(prepare.call_args.kwargs["settings"], {})
            self.assertNotIn("beforeTune", player.read_playback())
        self.assertEqual(json.loads(settings.read_text())["fps"], 60)

    def test_v2_scene_override_preserves_scene_options(self):
        self.wallpaper.state.mkdir()
        (self.wallpaper.state / "render-overrides.json").write_text('{"123":{"fps":60,"quality":"half"}}')
        self.wallpaper.item = lambda key: {"kind": "scene", "dir": "/scene"}
        self.wallpaper.scene_tools = lambda: ("renderer", "assets")
        config = {"fps": 30, "quality": "full", "options": {"fullscreen": "game"}}
        self.wallpaper.scene_config = lambda: config
        with patch.object(self.wallpaper, "validate_scene_options"), patch.object(self.wallpaper, "start_scene", side_effect=lambda *args: self.fake.start_scene()):
            self.assertEqual(self.wallpaper.run("apply", "123"), 0)
        self.assertEqual(json.loads(self.wallpaper.playback.read_text())["scene"],
                         {"fps": 60, "quality": "half", "options": {"fullscreen": "game"}})
        self.assertEqual(config["fps"], 30)

    def test_v2_video_overrides_are_scoped_to_library_id(self):
        self.wallpaper.state.mkdir()
        local = "local-" + "a" * 64
        values = {local: {"fps": 15, "quality": "half"}, "123": {"fps": 60, "quality": "full"}}
        (self.wallpaper.state / "render-overrides.json").write_text(json.dumps(values))
        with patch.object(backend, "prepare_video", return_value=str(self.video)) as prepare:
            for key in (local, "123", "456"):
                self.assertEqual(self.wallpaper.run("apply", key), 0)
                self.assertEqual(prepare.call_args.kwargs["settings"], values.get(key, {}))

    def test_cache_limit_after_apply_keeps_oversized_active_copy(self):
        cache = self.wallpaper.state / "video-cache"
        cache.mkdir(parents=True)
        (self.wallpaper.state / "cache-limit.json").write_text('{"limitMiB": 512}')
        target = cache / ("a" * 64 + ".mp4")
        with target.open("wb") as file:
            file.truncate(513 * 1024 * 1024)
        unused = cache / ("b" * 64 + ".mp4")
        unused.write_bytes(b"old")
        unrelated = cache / "original.mp4"
        unrelated.write_bytes(b"original")
        with patch.object(backend, "prepare_video", return_value=str(target)):
            self.assertEqual(self.wallpaper.run("apply", "123"), 0)
        self.assertEqual(self.wallpaper.active(), "123")
        self.assertTrue(target.exists())
        self.assertFalse(unused.exists())
        self.assertTrue(unrelated.exists())

    def test_history_preserves_legacy_selection_and_moves_repeats_to_front(self):
        self.wallpaper.state.mkdir()
        self.wallpaper.playback.write_text(json.dumps({"id": "123"}))
        self.wallpaper.run("apply", "456")
        self.assertEqual(self.wallpaper.read_playback()["history"], ["456", "123"])
        self.wallpaper.run("toggle")
        self.wallpaper.run("apply", "123")
        self.assertEqual(self.wallpaper.read_playback()["history"], ["123", "456"])
        with patch.object(self.wallpaper, "item", side_effect=RuntimeError("missing")):
            with self.assertRaises(RuntimeError):
                self.wallpaper.run("apply", "789")
        self.assertEqual(self.wallpaper.read_playback()["history"], ["123", "456"])

    def test_history_keeps_latest_fifty(self):
        for number in range(1, 52):
            self.wallpaper.run("apply", str(number))
        expected = [str(n) for n in range(51, 1, -1)]
        self.assertEqual(self.wallpaper.read_playback()["history"], expected)

    def test_apply_and_toggle_restore_original(self):
        self.assertEqual(self.wallpaper.run("apply", "123"), 0)
        self.assertEqual(self.current, str(self.video))
        self.assertEqual(self.wallpaper.run("toggle"), 0)
        self.assertEqual(self.current, str(self.original))

    def test_cycle_favorites_wraps_and_skips_missing_items(self):
        self.wallpaper.state.mkdir()
        (self.wallpaper.state / "favorites.json").write_text('["9", "2", "7", "4"]')
        def lookup(apps, key):
            return [] if key == "2" else [{"kind": "video"}]

        with patch.object(backend.library, "steam_apps", return_value=[]), \
             patch.object(backend.library, "items", side_effect=lookup):
            for direction, expected in [("next", "9"), ("next", "7"), ("next", "4"),
                                        ("next", "9"), ("previous", "4"), ("previous", "7"),
                                        ("previous", "9")]:
                self.assertEqual(self.wallpaper.run(direction + "-favorite"), 0)
                self.assertEqual(self.wallpaper.active(), expected)
            self.wallpaper.run("toggle")
            self.assertEqual(self.wallpaper.run("previous-favorite"), 0)
            self.assertEqual(self.wallpaper.active(), "4")

    def test_random_favorite_skips_active_missing_and_unsupported(self):
        self.wallpaper.state.mkdir()
        favorites = self.wallpaper.state / "favorites.json"
        favorites.write_text(json.dumps(["123", "456", "999", "789"]))
        self.wallpaper.run("apply", "123")
        items = {"456": [{"kind": "web"}], "789": [{"kind": "video"}]}
        with patch.object(backend.random, "shuffle"), \
             patch.object(backend.library, "steam_apps", return_value=[]), \
             patch.object(backend.library, "items", side_effect=lambda apps, key: items.get(key, [])):
            self.assertEqual(self.wallpaper.run("random-favorite"), 0)
            self.assertEqual(self.wallpaper.active(), "789")
            favorites.write_text('["789"]')
            self.assertEqual(self.wallpaper.run("random-favorite"), 0)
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
        previous_config = {"fps": 15, "quality": "full", "options": {"fullscreen": "continue"}}
        previous = {"id": "1", "kind": "scene", "target": str(self.original),
                    "restore": str(self.original), "scene": previous_config}
        current_config = {"fps": 60, "quality": "quarter", "options": {"battery": "pause"}}
        self.wallpaper.playback.write_text(json.dumps(previous))
        self.wallpaper.active = lambda: "1"
        self.wallpaper.item = lambda item_id: {"kind": "scene", "dir": f"/scene/{item_id}"}
        self.wallpaper.scene_tools = lambda: ("renderer", "assets")
        self.wallpaper.scene_config = lambda value=None: current_config if value is None else value

        def start(path, renderer, assets, config=None):
            if path == "/scene/2":
                raise RuntimeError("startup failed")
            self.fake.start_scene()

        with patch.object(self.wallpaper, "validate_scene_options") as validate, \
             patch.object(self.wallpaper, "start_scene", side_effect=start) as start_mock:
            with self.assertRaises(RuntimeError):
                self.wallpaper.run("apply", "2")
        validate.assert_called_once_with("renderer", current_config)
        self.assertEqual(start_mock.call_count, 2)
        self.assertEqual(start_mock.call_args_list[0].args, ("/scene/2", "renderer", "assets", current_config))
        self.assertEqual(start_mock.call_args_list[1].args, ("/scene/1", "renderer", "assets", previous_config))
        self.assertEqual(self.current, str(self.original))
        self.assertEqual(json.loads(self.wallpaper.playback.read_text()), previous)

    def test_legacy_scene_state_restores_with_current_settings(self):
        self.wallpaper.state.mkdir()
        previous = {"id": "1", "kind": "scene", "target": str(self.original), "restore": str(self.original)}
        current_config = {"fps": 30, "quality": "half", "options": {"msaa": "x2"}}
        self.wallpaper.playback.write_text(json.dumps(previous))
        self.wallpaper.active = lambda: "1"
        self.wallpaper.item = lambda item_id: {"kind": "scene", "dir": f"/scene/{item_id}"}
        self.wallpaper.scene_tools = lambda: ("renderer", "assets")
        self.wallpaper.scene_config = lambda value=None: current_config if value is None else value
        starts = []

        def start(path, renderer, assets, config=None):
            starts.append((path, renderer, assets, self.wallpaper.scene_config(config)))
            if len(starts) == 1:
                raise RuntimeError("startup failed")
            self.fake.start_scene()

        with patch.object(self.wallpaper, "validate_scene_options"), \
             patch.object(self.wallpaper, "start_scene", side_effect=start):
            with self.assertRaises(RuntimeError):
                self.wallpaper.run("apply", "2")
        self.assertEqual(starts[1], ("/scene/1", "renderer", "assets", current_config))

    def test_invalid_scene_snapshot_falls_back_to_current_settings(self):
        self.wallpaper.state.mkdir()
        previous = {"id": "1", "kind": "scene", "target": str(self.original),
                    "restore": str(self.original), "scene": {"fps": "invalid"}}
        current_config = {"fps": 30, "quality": "full", "options": {"msaa": "x2"}}
        self.wallpaper.playback.write_text(json.dumps(previous))
        self.wallpaper.active = lambda: "1"
        self.wallpaper.item = lambda item_id: {"kind": "scene", "dir": f"/scene/{item_id}"}
        self.wallpaper.scene_tools = lambda: ("renderer", "assets")

        def scene_config(value=None):
            if value is None:
                return current_config
            raise ValueError("Invalid rendering settings")

        self.wallpaper.scene_config = scene_config
        starts = []

        def start(path, renderer, assets, config=None):
            starts.append((path, renderer, assets, current_config if config is None else config))
            if len(starts) == 1:
                raise RuntimeError("startup failed")
            self.fake.start_scene()

        with patch.object(self.wallpaper, "validate_scene_options"), \
             patch.object(self.wallpaper, "start_scene", side_effect=start):
            with self.assertRaises(RuntimeError):
                self.wallpaper.run("apply", "2")
        self.assertEqual(starts[1], ("/scene/1", "renderer", "assets", current_config))

    def test_apply_saves_scene_settings_snapshot(self):
        self.wallpaper.active = lambda: ""
        self.wallpaper.item = lambda item_id: {"kind": "scene", "dir": f"/scene/{item_id}"}
        self.wallpaper.scene_tools = lambda: ("renderer", "assets")
        config = {"fps": 30, "quality": "half", "options": {"msaa": "x2"}}
        self.wallpaper.scene_config = lambda value=None: config if value is None else value
        with patch.object(self.wallpaper, "validate_scene_options") as validate, \
             patch.object(self.wallpaper, "start_scene", side_effect=lambda *args: self.fake.start_scene()) as start:
            self.assertEqual(self.wallpaper.run("apply", "123"), 0)
        validate.assert_called_once_with("renderer", config)
        start.assert_called_once_with("/scene/123", "renderer", "assets", config)
        self.assertEqual(json.loads(self.wallpaper.playback.read_text())["scene"], config)

    def test_external_background_change_stops_scene(self):
        self.wallpaper.state.mkdir()
        previous = {"id": "1", "kind": "scene", "target": "/previous.jpg", "restore": str(self.original)}
        self.wallpaper.playback.write_text(json.dumps(previous))
        with patch.object(self.wallpaper, "stop_scene") as stop:
            self.assertEqual(self.wallpaper.run("status"), 0)
        stop.assert_called_once()


if __name__ == "__main__":
    unittest.main()
