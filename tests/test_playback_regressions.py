"""Regression tests for verified wallpaper playback and recovery."""

import contextlib
import copy
import fcntl
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import types
import unittest
from pathlib import Path
from unittest.mock import patch

from core import cli
from core.errors import ExitCode
from core.wallpaper import fullscreen, local, options as scene_options
from core.wallpaper import playback as backend
from core.wallpaper.desktop import (
    DesktopUnavailable, OmarchyUnavailable, PlaybackFailed, WallpaperMissing,
)
from core.wallpaper.state import save_state
from fake_desktop import FakeDesktop


ROOT = Path(__file__).resolve().parents[1]
TIMEOUTS = ("poll_interval", "video_timeout", "transition_timeout",
            "layer_timeout", "reconcile_timeout", "background_timeout")


class PlaybackCase(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        self.original = self.root / "original.jpg"
        self.original.write_bytes(b"jpeg")
        self.current = str(self.original)
        self.fake = FakeDesktop()
        self.fake.set_media(self.current)
        self.player = backend.Wallpaper({"fallback": str(self.original)}, desktop=self.fake)
        self.state = self.root / "state"
        self.player.state = self.state
        self.player.playback = self.state / "playback.json"
        self.player.background = self.root / "omarchy/current/background"
        self.player.current = lambda: self.current
        self.player.scene_active = lambda: self.fake.scene_service
        self.player.set_background = self.set_background
        self.player.stop_scene = self.stop_scene
        self.player.start_scene = self.start_scene
        self.player.item = self.item
        self.player.scene_tools = lambda: ("renderer", "/assets")
        self.player.validate_scene_options = lambda *args: None
        self.player.scene_config = self.scene_config
        for name in TIMEOUTS:
            setattr(self.player, name, 0)
        self.items = {}
        self.current_config = {
            "fps": 30, "quality": "full",
            "options": dict(scene_options.DEFAULTS),
        }
        self.scene_starts = []
        self.scene_fail_paths = set()
        self.stop_calls = 0
        self.unready_paths = set()
        self.background_calls = []

    def scene_config(self, value=None):
        if value is None:
            return copy.deepcopy(self.current_config)
        if (not isinstance(value, dict)
                or value.get("fps") not in (15, 30, 60, 120)
                or value.get("quality") not in ("full", "half", "quarter")):
            raise ValueError("Invalid rendering settings")
        result = copy.deepcopy(value)
        result.setdefault("options", dict(scene_options.DEFAULTS))
        result["options"] = scene_options.validate(result["options"])
        return result

    def set_background(self, path):
        resolved = str(Path(path).resolve())
        if self.current == resolved:
            return
        self.background_calls.append(resolved)
        self.current = resolved
        self.fake.set_media(resolved)
        if resolved in self.unready_paths:
            self.fake.render_ready = False
            self.fake.time_pos = 0.0

    def start_scene(self, path, renderer, assets, config=None):
        self.scene_starts.append((path, renderer, assets, copy.deepcopy(config)))
        if path in self.scene_fail_paths:
            raise RuntimeError("renderer launch failed")
        self.fake.start_scene()

    def stop_scene(self):
        self.stop_calls += 1
        self.fake.stop_scene()

    def item(self, item_id):
        if item_id in self.items:
            return copy.deepcopy(self.items[item_id])
        raise RuntimeError("Wallpaper not found")

    def add_video(self, item_id, name=None, content=b"video"):
        path = self.root / (name or f"video-{item_id}.mp4")
        path.write_bytes(content)
        self.items[item_id] = {"kind": "video", "file": str(path)}
        return path

    def add_scene(self, item_id, path=None):
        directory = path or str(self.root / f"scene-{item_id}")
        Path(directory).mkdir(parents=True, exist_ok=True)
        self.items[item_id] = {"kind": "scene", "dir": directory}
        return directory

    def active_video(self, item_id="123"):
        self.add_video(item_id)
        self.assertEqual(self.player.run("apply", item_id), ExitCode.SUCCESS)
        self.assertEqual(self.player.active(), item_id)
        self.assertEqual(self.current, str((self.root / f"video-{item_id}.mp4").resolve()))
        self.assertTrue(self.fake.suspended)

    def active_scene(self, item_id="333"):
        self.add_scene(item_id)
        self.assertEqual(self.player.run("apply", item_id), ExitCode.SUCCESS)
        self.assertEqual(self.player.active(), item_id)
        self.assertTrue(self.fake.scene_service)
        self.assertTrue(self.fake.scene_layer)
        self.assertFalse(self.fake.suspended)
        return self.state / "playback.json"

    def playback(self):
        return self.player.read_playback()

    def set_monitor_layers(self, monitor, entries):
        self.fake.per_monitor_layers[monitor] = entries


class ApplyAndVerifyTests(PlaybackCase):
    def test_successful_video_apply_saves_state_and_confirms_layers(self):
        video = self.add_video("123")
        self.assertEqual(self.player.run("apply", "123"), ExitCode.SUCCESS)
        state = self.playback()
        self.assertEqual(state, {
            "id": "123", "kind": "video", "target": str(video.resolve()),
            "video": {}, "restore": str(self.original), "history": ["123"],
        })
        self.assertEqual(self.player.active(), "123")
        self.assertEqual(self.current, str(video.resolve()))
        self.assertTrue(self.fake.suspended)
        self.assertEqual(self.player.run("status"), ExitCode.SUCCESS)
        self.assertEqual(self.player.active(), "123")
        self.assertEqual(self.playback(), state)

    def test_video_apply_refreshes_owe_and_waits_for_readiness(self):
        video = self.add_video("123")
        self.unready_paths.add(str(video.resolve()))

        def became_ready():
            self.fake.render_ready = True
            self.fake.time_pos = 2.0

        self.fake.on_refresh = became_ready
        self.assertEqual(self.player.run("apply", "123"), ExitCode.SUCCESS)
        self.assertEqual(self.fake.owe_refresh_calls, 1)
        self.assertEqual(self.player.active(), "123")

    def test_static_video_layer_conflict_blocks_active_and_rolls_back(self):
        video = self.add_video("123")
        self.set_monitor_layers("DP-1", [
            {"level": "0", "namespace": "owe-background", "pid": 1},
            {"level": "0", "namespace": "omarchy-background", "pid": 2},
        ])
        with self.assertRaises(PlaybackFailed):
            self.player.run("apply", "123")
        self.assertEqual(self.current, str(self.original))
        self.assertFalse(self.player.playback.exists())
        self.assertEqual(self.player.active(), "")
        self.assertFalse(self.fake.suspended)

    def test_stale_shell_layer_never_reports_video_active(self):
        video = self.add_video("123")
        self.current = str(video.resolve())
        self.fake.set_media(self.current)
        self.fake.suspended = True
        self.set_monitor_layers("DP-1", [
            {"level": "0", "namespace": "owe-background", "pid": 1},
            {"level": "0", "namespace": "omarchy-background", "pid": 2},
        ])
        self.state.mkdir(parents=True, exist_ok=True)
        save_state(self.player.playback, {
            "id": "123", "kind": "video", "target": str(video.resolve()),
            "restore": str(self.original), "history": ["123"],
        })
        self.assertEqual(self.player.active(), "")
        self.assertEqual(self.player.run("status"), ExitCode.SUCCESS)
        self.assertEqual(self.player.active(), "")
        self.assertEqual(self.current, str(video.resolve()))
        self.assertEqual(self.playback()["id"], "123")

    def test_video_verification_checks_renderer_and_pause_fields(self):
        self.active_video("123")
        state_target = self.playback()["target"]
        self.assertEqual(self.player.active(), "123")
        failures = [
            ("render_ready", False),
            ("render_error", "decode failed"),
            ("render_outputs", 0),
            ("has_video", False),
            ("time_pos", 0.0),
            ("media_ready", False),
            ("render_alive", False),
            ("job_running", True),
            ("engine", "shell"),
            ("loaded_path", str(self.original)),
            ("source_path", str(self.original)),
            ("render_kind", "still"),
            ("render_path", str(self.original)),
        ]
        for attribute, value in failures:
            with self.subTest(attribute=attribute):
                original = getattr(self.fake, attribute)
                setattr(self.fake, attribute, value)
                try:
                    self.assertEqual(self.player.active(), "")
                finally:
                    setattr(self.fake, attribute, original)
        for attribute in ("paused", "manual_pause", "idle_pause", "render_paused"):
            with self.subTest(paused=attribute):
                original_position = self.fake.time_pos
                original_flag = getattr(self.fake, attribute)
                self.fake.time_pos = 0.0
                setattr(self.fake, attribute, True)
                try:
                    self.assertEqual(self.player.active(), "123")
                finally:
                    self.fake.time_pos = original_position
                    setattr(self.fake, attribute, original_flag)
        self.assertEqual(self.playback()["target"], state_target)

    def test_multi_monitor_conflicts_fail_video_verification(self):
        self.fake.monitors = ["DP-1", "DP-2"]
        self.active_video("123")
        self.assertEqual(self.player.active(), "123")
        conflicts = {
            "missing owe": [
                {"level": "1", "namespace": "omarchy-background", "pid": 2},
            ],
            "shell covering video": [
                {"level": "0", "namespace": "owe-background", "pid": 1},
                {"level": "0", "namespace": "omarchy-background", "pid": 2},
            ],
            "scene over video": [
                {"level": "0", "namespace": "owe-background", "pid": 1},
                {"level": "0", "namespace": "linux-wallpaperengine", "pid": 3},
                {"level": "1", "namespace": "omarchy-background", "pid": 2},
            ],
        }
        for name, entries in conflicts.items():
            with self.subTest(conflict=name):
                self.set_monitor_layers("DP-2", entries)
                self.assertEqual(self.player.active(), "")
        self.fake.monitors = []
        self.assertEqual(self.player.active(), "")

    def test_static_transition_requires_clean_shell_layers(self):
        self.assertTrue(self.player.static_layers_ready(str(self.original)))
        self.fake.monitors = ["DP-1", "DP-2"]
        self.assertTrue(self.player.static_layers_ready(str(self.original)))
        bad_layers = {
            "click layer": [
                {"level": "1", "namespace": "omarchy-background", "pid": 2},
            ],
            "missing shell": [
                {"level": "0", "namespace": "owe-background", "pid": 1},
            ],
            "scene layer": [
                {"level": "0", "namespace": "omarchy-background", "pid": 2},
                {"level": "0", "namespace": "linux-wallpaperengine", "pid": 3},
            ],
        }
        for name, entries in bad_layers.items():
            with self.subTest(conflict=name):
                self.set_monitor_layers("DP-2", entries)
                self.assertFalse(self.player.static_layers_ready(str(self.original)))
        self.fake.engine = "renderer"
        self.fake.source_kind = "video"
        self.set_monitor_layers("DP-2", [
            {"level": "0", "namespace": "omarchy-background", "pid": 2},
        ])
        self.assertFalse(self.player.static_layers_ready(str(self.original)))


class ThemeIntroStaticTests(PlaybackCase):
    def theme_still(self):
        base = self.root / "theme/backgrounds"
        (base / "intros").mkdir(parents=True)
        (base / "loops").mkdir(parents=True)
        still = base / "1-totoro.webp"
        intro = base / "intros/1-totoro.mp4"
        loop = base / "loops/1-totoro.mp4"
        still.write_bytes(b"webp")
        intro.write_bytes(b"intro")
        loop.write_bytes(b"loop")
        return still, intro, loop

    def use_theme_state(self, still, clip, intro=False, source_kind="still", loaded=None):
        self.current = str(still.resolve())
        self.fake.suspended = True
        self.fake.engine = "renderer"
        self.fake.source_kind = source_kind
        self.fake.source_path = str(still.resolve()) if intro else str(clip.resolve())
        self.fake.loaded_path = "" if intro and loaded is None else str((loaded or clip).resolve())
        self.fake.loaded_kind = "" if intro and loaded is None else "video"
        self.fake.intro = intro
        self.fake.render_kind = "video"
        self.fake.render_path = str(clip.resolve())
        self.fake.render_ready = True
        self.fake.render_outputs = 1
        self.fake.has_video = True
        self.fake.time_pos = 1.5
        self.fake.render_error = ""
        self.fake.media_ready = True
        self.fake.render_alive = True
        self.fake.job_running = False
        for monitor in self.fake.monitors:
            self.set_monitor_layers(monitor, [
                {"level": "0", "namespace": "owe-background", "pid": 1},
                {"level": "1", "namespace": "omarchy-background", "pid": 2},
            ])

    def test_theme_intro_and_loop_are_valid_static_playback(self):
        still, intro, loop = self.theme_still()
        self.use_theme_state(still, intro, intro=True)
        self.assertTrue(self.player.static_layers_ready(str(still)))
        self.use_theme_state(still, loop, intro=False, source_kind="video")
        self.assertTrue(self.player.static_layers_ready(str(still)))
        self.fake.time_pos = 0.0
        self.fake.paused = True
        self.assertTrue(self.player.static_layers_ready(str(still)))

    def test_theme_static_playback_requires_ready_theme_clip(self):
        still, intro, _loop = self.theme_still()
        self.use_theme_state(still, intro, intro=True)
        failures = [
            ("render_path", str(self.original)),
            ("source_path", str(self.original)),
            ("render_kind", "still"),
            ("render_ready", False),
            ("render_error", "decode failed"),
            ("render_outputs", 0),
            ("has_video", False),
            ("time_pos", 0.0),
            ("media_ready", False),
            ("render_alive", False),
            ("job_running", True),
            ("engine", "shell"),
        ]
        for attribute, value in failures:
            with self.subTest(attribute=attribute):
                original = getattr(self.fake, attribute)
                setattr(self.fake, attribute, value)
                try:
                    self.assertFalse(self.player.static_layers_ready(str(still)))
                finally:
                    setattr(self.fake, attribute, original)

    def test_theme_intro_flag_must_match_the_playing_clip(self):
        still, intro, loop = self.theme_still()
        self.use_theme_state(still, loop, intro=False, source_kind="video")
        self.fake.intro = True
        self.fake.source_path = str(still.resolve())
        self.fake.loaded_path = ""
        self.fake.loaded_kind = ""
        self.assertFalse(self.player.static_layers_ready(str(still)))
        self.use_theme_state(still, intro, intro=False, source_kind="video")
        self.assertFalse(self.player.static_layers_ready(str(still)))
        intro.unlink()
        self.use_theme_state(still, loop, intro=True)
        self.assertFalse(self.player.static_layers_ready(str(still)))

    def test_theme_static_rejects_unavailable_owe_but_shell_still_tolerates_it(self):
        still, intro, _loop = self.theme_still()
        self.use_theme_state(still, intro, intro=True)
        self.fake.owe_available = False
        self.assertFalse(self.player.static_layers_ready(str(still)))
        self.current = str(self.original.resolve())
        self.fake.suspended = False
        self.set_monitor_layers("DP-1", [
            {"level": "0", "namespace": "omarchy-background", "pid": 2},
        ])
        self.assertTrue(self.player.static_layers_ready(str(self.original)))
        self.set_monitor_layers("DP-1", [
            {"level": "0", "namespace": "owe-background", "pid": 1},
            {"level": "1", "namespace": "omarchy-background", "pid": 2},
        ])
        self.fake.owe_available = True
        self.assertFalse(self.player.static_layers_ready(str(self.original)))

    def test_theme_static_rejects_mixed_monitor_modes(self):
        still, intro, _loop = self.theme_still()
        self.fake.monitors = ["DP-1", "DP-2"]
        self.use_theme_state(still, intro, intro=True)
        self.assertTrue(self.player.static_layers_ready(str(still)))
        self.set_monitor_layers("DP-2", [
            {"level": "0", "namespace": "omarchy-background", "pid": 2},
        ])
        self.assertFalse(self.player.static_layers_ready(str(still)))

    def test_theme_intro_transition_is_not_confirmed_as_plain_shell_still(self):
        still, _intro, _loop = self.theme_still()
        self.current = str(still.resolve())
        self.fake.set_media(self.current)
        self.fake.intro = True
        self.set_monitor_layers("DP-1", [
            {"level": "0", "namespace": "omarchy-background", "pid": 2},
        ])
        self.assertFalse(self.player.static_layers_ready(str(still)))
        self.fake.intro = False
        self.assertTrue(self.player.static_layers_ready(str(still)))

    def test_manual_theme_background_keeps_shell_suspended_while_clip_plays(self):
        still, intro, _loop = self.theme_still()
        self.active_video("123")
        previous = self.playback()
        self.use_theme_state(still, intro, intro=True)
        self.fake.suspended_calls.clear()
        self.assertEqual(self.player.run("status"), ExitCode.SUCCESS)
        self.assertEqual(self.current, str(still.resolve()))
        self.assertEqual(self.playback(), previous)
        self.assertEqual(self.fake.suspended_calls, [])

    def test_benchmark_scene_trials_preserve_first_config_and_options(self):
        from core.wallpaper import benchmark
        self.add_scene("333")
        self.assertEqual(self.player.run("apply", "333"), ExitCode.SUCCESS)
        original = self.playback()["scene"]
        for args in (["15", "full"], ["15", "half"]):
            self.assertEqual(benchmark.tune(self.player, benchmark.revision(self.player), args), 0)
            self.assertEqual(self.playback()["beforeTune"], original)
            self.assertEqual(self.scene_starts[-1][-1]["options"], original["options"])
        self.assertEqual(benchmark.tune(self.player, benchmark.revision(self.player), ["undo"]), 0)
        self.assertEqual(self.scene_starts[-1][-1], original)
        self.assertNotIn("beforeTune", self.playback())

    def test_scene_apply_copies_theme_still_without_triggering_intro(self):
        still, _intro, _loop = self.theme_still()
        self.active_video("123")
        self.player.settings = {"fallback": str(still)}
        self.add_scene("333")
        self.assertEqual(self.player.run("apply", "333"), ExitCode.SUCCESS)
        backdrop = Path(self.current)
        self.assertEqual(backdrop.parent, self.state.resolve())
        self.assertTrue(backdrop.is_file())
        self.assertFalse(any(self.player.theme_clips(backdrop).values()))
        saved = self.playback()
        self.assertEqual(saved["target"], str(backdrop))
        self.assertEqual(saved["restore"], str(self.original.resolve()))
        self.assertTrue(self.fake.scene_layer)
        self.assertEqual(self.player.active(), "333")
        self.assertEqual(self.player.run("toggle"), ExitCode.SUCCESS)
        self.assertEqual(self.current, str(self.original.resolve()))
        self.assertFalse(self.fake.scene_service)

    def test_toggle_to_theme_background_waits_for_intro_playback(self):
        still, intro, _loop = self.theme_still()
        self.active_video("123")
        state = self.playback()
        save_state(self.player.playback, dict(state, restore=str(still.resolve())))

        def trigger(path):
            self.use_theme_state(still, intro, intro=True)

        self.player.set_background = trigger
        self.assertEqual(self.player.run("toggle"), ExitCode.SUCCESS)
        self.assertEqual(self.current, str(still.resolve()))


class FailureRollbackTests(PlaybackCase):
    def test_failed_video_apply_restores_previous_static_background(self):
        video = self.add_video("456")
        self.unready_paths.add(str(video.resolve()))
        with self.assertRaisesRegex(PlaybackFailed, "Video playback did not become ready"):
            self.player.run("apply", "456")
        self.assertEqual(self.current, str(self.original))
        self.assertFalse(self.player.playback.exists())
        self.assertEqual(self.player.active(), "")
        self.assertFalse(self.fake.suspended)
        self.assertTrue(self.player.static_layers_ready(str(self.original)))

    def test_failed_video_apply_restores_previous_video_state(self):
        old = self.add_video("123")
        new = self.add_video("456")
        self.assertEqual(self.player.run("apply", "123"), ExitCode.SUCCESS)
        previous_state = self.playback()
        self.unready_paths.add(str(new.resolve()))
        with self.assertRaises(PlaybackFailed):
            self.player.run("apply", "456")
        self.assertEqual(self.current, str(old.resolve()))
        self.assertEqual(self.playback(), previous_state)
        self.assertEqual(self.player.active(), "123")
        self.assertTrue(self.fake.suspended)

    def test_failed_scene_launch_restores_previous_static_background(self):
        self.add_scene("222")
        self.scene_fail_paths.add(self.items["222"]["dir"])
        with self.assertRaisesRegex(PlaybackFailed, "Renderer failed to start"):
            self.player.run("apply", "222")
        self.assertEqual(self.current, str(self.original))
        self.assertFalse(self.player.playback.exists())
        self.assertEqual(self.player.active(), "")
        self.assertFalse(self.fake.scene_service)
        self.assertFalse(self.fake.scene_layer)
        self.assertFalse(self.fake.suspended)
        self.assertTrue(self.player.static_layers_ready(str(self.original)))

    def test_failed_scene_launch_restores_previous_scene_with_saved_config(self):
        self.add_scene("111")
        self.current_config = {
            "fps": 15, "quality": "half",
            "options": {**scene_options.DEFAULTS, "fullscreen": "game"},
        }
        self.active_scene("111")
        saved = self.playback()
        self.assertEqual(saved["scene"], self.current_config)
        self.current_config = {
            "fps": 60, "quality": "quarter",
            "options": {**scene_options.DEFAULTS, "fullscreen": "pause"},
        }
        self.add_scene("222")
        self.scene_fail_paths.add(self.items["222"]["dir"])
        before_starts = len(self.scene_starts)
        with self.assertRaises(PlaybackFailed):
            self.player.run("apply", "222")
        self.assertEqual(self.playback(), saved)
        self.assertEqual(len(self.scene_starts), before_starts + 2)
        self.assertEqual(self.scene_starts[-1][0], self.items["111"]["dir"])
        self.assertEqual(self.scene_starts[-1][3], saved["scene"])
        self.assertEqual(self.player.active(), "111")
        self.assertTrue(self.fake.scene_service)
        self.assertTrue(self.fake.scene_layer)

    def test_toggle_failure_restores_active_video(self):
        video = self.add_video("123")
        self.active_video("123")
        previous_state = self.playback()
        self.unready_paths.add(str(self.original))

        def fail_static(path):
            resolved = str(Path(path).resolve())
            self.background_calls.append(resolved)
            self.current = resolved
            self.fake.set_media(resolved)
            if resolved == str(self.original):
                raise PlaybackFailed("still failed")

        self.player.set_background = fail_static
        with self.assertRaises(PlaybackFailed):
            self.player.run("toggle")
        self.assertEqual(self.current, str(video.resolve()))
        self.assertEqual(self.playback(), previous_state)
        self.assertEqual(self.player.active(), "123")
        self.assertTrue(self.fake.suspended)

    def test_missing_sources_fail_before_switching(self):
        self.items["123"] = {"kind": "video", "file": str(self.root / "missing.mp4")}
        with self.assertRaises(WallpaperMissing):
            self.player.run("apply", "123")
        self.assertEqual(self.current, str(self.original))
        self.assertEqual(self.background_calls, [])
        self.assertFalse(self.player.playback.exists())

        missing = self.root / "deleted.mp4"
        key = "local-" + "a" * 64
        folder = self.state / "videos"
        folder.mkdir(parents=True)
        save_state(folder / (key + ".json"), {"file": str(missing)})
        self.player.item = backend.Wallpaper.item.__get__(self.player)
        with self.assertRaises(WallpaperMissing):
            self.player.run("apply", key)
        self.assertEqual(self.current, str(self.original))
        self.assertEqual(self.background_calls, [])
        self.assertFalse(self.player.playback.exists())

    def test_missing_prepared_copy_is_reported_without_switching(self):
        self.add_video("123")
        with patch("core.wallpaper.playback.prepare_video", return_value=str(self.root / "gone.mp4")):
            with self.assertRaises(WallpaperMissing):
                self.player.run("apply", "123")
        self.assertEqual(self.current, str(self.original))
        self.assertEqual(self.background_calls, [])

    def test_omarchy_ipc_unavailable_keeps_wallpaper_and_state(self):
        self.add_video("123")
        self.fake.shell_ok = False
        with self.assertRaises(OmarchyUnavailable):
            self.player.run("apply", "123")
        self.assertEqual(self.current, str(self.original))
        self.assertEqual(self.background_calls, [])
        self.assertFalse(self.player.playback.exists())

    def test_owe_unavailable_during_apply_rolls_back(self):
        self.add_video("123")
        self.fake.owe_available = False
        with self.assertRaises(DesktopUnavailable):
            self.player.run("apply", "123")
        self.assertEqual(self.current, str(self.original))
        self.assertFalse(self.player.playback.exists())
        self.assertFalse(self.fake.suspended)

    def test_missing_renderer_does_not_stop_previous_scene(self):
        self.add_scene("111")
        self.active_scene("111")
        previous_state = self.playback()
        self.add_scene("222")
        stops = self.stop_calls
        self.player.scene_tools = lambda: (_ for _ in ()).throw(
            backend.MissingRenderer("missing"))
        with self.assertRaises(backend.MissingRenderer):
            self.player.run("apply", "222")
        self.assertEqual(self.stop_calls, stops)
        self.assertEqual(self.playback(), previous_state)
        self.assertEqual(self.player.active(), "111")


class RestartAndRecoveryTests(PlaybackCase):
    def test_cold_start_retries_saved_video_until_shell_returns(self):
        self.active_video("123")
        saved = self.playback()
        link = self.root / "current"
        link.symlink_to(saved["target"])
        desktop = FakeDesktop()
        desktop.set_media(saved["target"])
        desktop.shell_ok = False
        with patch.object(backend, "state_dir", return_value=self.state), \
                patch.object(backend, "current_background", return_value=link):
            player = backend.Wallpaper({}, desktop=desktop)
        player.scene_active = lambda: False
        player.reconcile_timeout = 0

        def status():
            with contextlib.redirect_stdout(io.StringIO()) as output:
                player.run("status", "--json")
            return json.loads(output.getvalue())

        self.assertTrue(status().get("retry"))
        desktop.shell_ok = True
        self.assertEqual(status()["active"], "123")
        self.assertNotIn("retry", status())
        desktop.suspended = False
        desktop.shell_ok = False
        link.unlink()
        link.symlink_to(self.original)
        self.assertNotIn("retry", status())
        self.assertEqual(player.read_playback(), saved)

    def test_monitor_outage_does_not_restart_a_healthy_scene(self):
        self.active_scene("333")
        saved = self.playback()
        starts = len(self.scene_starts)
        self.fake.hypr_available = False
        for _ in range(3):
            self.player.refresh_status()
        self.fake.hypr_available = True
        self.player.refresh_status()
        self.assertEqual(len(self.scene_starts), starts)
        self.assertEqual(self.playback(), saved)
        self.assertEqual(self.player.active(), "333")

    def test_manual_change_during_scene_lookup_wins(self):
        self.active_scene("333")
        self.fake.stop_scene()
        manual = self.root / "manual.jpg"
        manual.write_bytes(b"manual")
        starts = len(self.scene_starts)

        def lookup():
            self.set_background(str(manual))
            return "renderer", "/assets"

        self.player.scene_tools = lookup
        self.player.refresh_status()
        self.assertEqual(self.current, str(manual))
        self.assertEqual(len(self.scene_starts), starts)

    def test_shell_restart_status_recovers_video_layer_without_changing_target(self):
        self.active_video("123")
        previous_state = self.playback()
        calls = len(self.background_calls)
        self.fake.suspended = False
        self.assertEqual(self.player.active(), "")
        self.assertEqual(self.player.run("status"), ExitCode.SUCCESS)
        self.assertTrue(self.fake.suspended)
        self.assertEqual(self.player.active(), "123")
        self.assertEqual(self.playback(), previous_state)
        self.assertEqual(len(self.background_calls), calls)
        self.assertEqual(self.fake.suspended_calls[-1], True)

    def test_shell_restart_status_refreshes_and_recovers_video(self):
        self.active_video("123")
        self.fake.suspended = False
        self.fake.render_ready = False
        self.fake.time_pos = 0.0

        def became_ready():
            self.fake.render_ready = True
            self.fake.time_pos = 1.0

        self.fake.on_refresh = became_ready
        self.assertEqual(self.player.run("status"), ExitCode.SUCCESS)
        self.assertGreaterEqual(self.fake.owe_refresh_calls, 1)
        self.assertEqual(self.player.active(), "123")
        self.assertTrue(self.fake.suspended)

    def test_status_recovers_after_temporary_shell_unavailability(self):
        self.active_video("123")
        self.fake.suspended = False
        self.fake.shell_ok = False
        self.assertEqual(self.player.run("status"), ExitCode.SUCCESS)
        self.assertEqual(self.player.active(), "")
        self.assertEqual(self.current, self.playback()["target"])
        self.fake.shell_ok = True
        self.assertEqual(self.player.run("status"), ExitCode.SUCCESS)
        self.assertEqual(self.player.active(), "123")
        self.assertTrue(self.fake.suspended)

    def test_status_survives_temporary_owe_unavailability(self):
        self.active_video("123")
        self.fake.suspended = False
        self.fake.owe_available = False
        self.assertEqual(self.player.run("status"), ExitCode.SUCCESS)
        self.assertEqual(self.player.active(), "")
        self.assertEqual(self.current, self.playback()["target"])
        self.fake.owe_available = True
        self.assertEqual(self.player.run("status"), ExitCode.SUCCESS)
        self.assertEqual(self.player.active(), "123")

    def test_status_survives_desktop_query_failures(self):
        self.active_video("123")
        self.fake.suspended = False
        for attribute in ("owe_available", "hypr_available"):
            with self.subTest(unavailable=attribute):
                setattr(self.fake, attribute, False)
                self.assertEqual(self.player.run("status"), ExitCode.SUCCESS)
                self.assertEqual(self.player.active(), "")
                setattr(self.fake, attribute, True)
        self.fake.monitors = []
        self.assertEqual(self.player.run("status"), ExitCode.SUCCESS)
        self.assertEqual(self.player.active(), "")
        self.assertEqual(self.current, self.playback()["target"])

    def test_scene_shell_restart_unsuspends_without_restarting_renderer(self):
        self.active_scene("333")
        previous_state = self.playback()
        self.fake.suspended = True
        self.assertEqual(self.player.active(), "")
        starts = len(self.scene_starts)
        self.assertEqual(self.player.run("status"), ExitCode.SUCCESS)
        self.assertFalse(self.fake.suspended)
        self.assertEqual(self.player.active(), "333")
        self.assertEqual(self.playback(), previous_state)
        self.assertEqual(len(self.scene_starts), starts)

    def test_scene_status_restarts_renderer_when_service_gone(self):
        self.active_scene("333")
        saved = self.playback()
        self.fake.stop_scene()
        self.assertEqual(self.player.active(), "")
        before_starts = len(self.scene_starts)
        self.assertEqual(self.player.run("status"), ExitCode.SUCCESS)
        self.assertEqual(len(self.scene_starts), before_starts + 1)
        self.assertEqual(self.scene_starts[-1][3], saved["scene"])
        self.assertEqual(self.player.active(), "333")
        self.assertEqual(self.playback(), saved)
        self.assertTrue(self.fake.scene_service)

    def test_scene_verification_accepts_portable_desktop_layer_namespace(self):
        self.active_scene("333")
        self.set_monitor_layers("DP-1", [
            {"level": "0", "namespace": "owe-background", "pid": 1},
            {"level": "0", "namespace": "omarchy-background", "pid": 2},
            {"level": "1", "namespace": "desktop", "pid": 3},
        ])
        self.assertEqual(self.player.active(), "333")
        self.set_monitor_layers("DP-1", [
            {"level": "0", "namespace": "owe-background", "pid": 1},
            {"level": "0", "namespace": "omarchy-background", "pid": 2},
            {"level": "1", "namespace": "desktop-widget", "pid": 3},
        ])
        self.assertEqual(self.player.active(), "")

    def test_scene_verification_requires_scene_layer_on_every_monitor(self):
        self.fake.monitors = ["DP-1", "DP-2"]
        self.active_scene("333")
        self.assertEqual(self.player.active(), "333")
        self.set_monitor_layers("DP-2", [
            {"level": "0", "namespace": "omarchy-background", "pid": 2},
        ])
        self.assertEqual(self.player.active(), "")
        self.fake.monitors = []
        self.assertEqual(self.player.active(), "")

    def test_manual_background_change_stops_scene_and_is_not_overwritten(self):
        self.active_scene("333")
        previous_state = self.playback()
        manual = self.root / "manual.jpg"
        manual.write_bytes(b"manual")
        self.current = str(manual.resolve())
        self.fake.set_media(self.current)
        calls = len(self.background_calls)
        self.assertEqual(self.player.run("status"), ExitCode.SUCCESS)
        self.assertEqual(self.current, str(manual.resolve()))
        self.assertFalse(self.fake.scene_service)
        self.assertFalse(self.fake.scene_layer)
        self.assertEqual(self.playback(), previous_state)
        self.assertEqual(self.player.active(), "")
        self.assertEqual(len(self.background_calls), calls)
        starts = len(self.scene_starts)
        self.assertEqual(self.player.run("status"), ExitCode.SUCCESS)
        self.assertEqual(self.current, str(manual.resolve()))
        self.assertEqual(len(self.background_calls), calls)
        self.assertEqual(len(self.scene_starts), starts)

    def test_manual_still_after_video_releases_suspended_shell_once(self):
        self.active_video("123")
        previous_state = self.playback()
        manual = self.root / "manual.jpg"
        manual.write_bytes(b"manual")
        self.current = str(manual.resolve())
        self.fake.set_media(self.current)
        # Omarchy may leave the shell suspended after a manual still change.
        self.fake.suspended = True
        calls = len(self.background_calls)
        self.assertEqual(self.player.run("status"), ExitCode.SUCCESS)
        self.assertFalse(self.fake.suspended)
        self.assertEqual(self.current, str(manual.resolve()))
        self.assertEqual(self.playback(), previous_state)
        self.assertEqual(self.player.active(), "")
        self.assertEqual(len(self.background_calls), calls)
        suspended_calls = len(self.fake.suspended_calls)
        self.assertEqual(self.player.run("status"), ExitCode.SUCCESS)
        self.assertEqual(len(self.fake.suspended_calls), suspended_calls)

    def test_lock_contention_skips_reconciliation_and_apply(self):
        self.active_video("123")
        self.fake.suspended = False
        suspended_calls = len(self.fake.suspended_calls)
        with (self.state / "lock").open("w") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            try:
                self.assertEqual(self.player.run("status"), ExitCode.SUCCESS)
                self.assertEqual(len(self.fake.suspended_calls), suspended_calls)
                self.assertEqual(self.player.active(), "")
                self.assertEqual(self.player.run("apply", "123"), ExitCode.FAILURE)
                self.assertEqual(len(self.fake.suspended_calls), suspended_calls)
            finally:
                fcntl.flock(lock, fcntl.LOCK_UN)
        self.assertEqual(self.player.run("status"), ExitCode.SUCCESS)
        self.assertEqual(self.player.active(), "123")

    def test_confirmed_video_is_not_reconciled_repeatedly(self):
        self.active_video("123")
        self.fake.suspended_calls.clear()
        for _ in range(5):
            self.assertEqual(self.player.run("status"), ExitCode.SUCCESS)
            self.assertEqual(self.player.active(), "123")
        self.assertEqual(self.fake.suspended_calls, [])
        self.assertEqual(self.fake.owe_refresh_calls, 0)


class ReapplyAndTransitionsTests(PlaybackCase):
    def test_reapply_active_video_restores_missing_video_layer(self):
        self.add_video("123")
        self.active_video("123")
        previous_state = self.playback()
        self.fake.suspended = False
        self.assertEqual(self.player.active(), "")
        self.assertEqual(self.player.run("apply", "123"), ExitCode.SUCCESS)
        self.assertTrue(self.fake.suspended)
        self.assertEqual(self.player.active(), "123")
        self.assertEqual(self.playback(), previous_state)
        self.assertEqual(self.playback()["history"], ["123"])

    def test_reapply_active_video_refreshes_unready_owe(self):
        self.add_video("123")
        self.active_video("123")
        self.fake.render_ready = False
        self.fake.time_pos = 0.0

        def became_ready():
            self.fake.render_ready = True
            self.fake.time_pos = 2.0

        self.fake.on_refresh = became_ready
        self.assertEqual(self.player.active(), "")
        self.assertEqual(self.player.run("apply", "123"), ExitCode.SUCCESS)
        self.assertEqual(self.fake.owe_refresh_calls, 1)
        self.assertEqual(self.player.active(), "123")

    def test_reapply_active_scene_restarts_missing_renderer(self):
        self.add_scene("333")
        self.active_scene("333")
        saved = self.playback()
        self.fake.stop_scene()
        self.assertEqual(self.player.active(), "")
        self.assertEqual(self.player.run("apply", "333"), ExitCode.SUCCESS)
        self.assertEqual(self.player.active(), "333")
        self.assertEqual(self.playback(), saved)

    def test_toggle_scene_and_video_round_trips(self):
        self.add_scene("333")
        self.active_scene("333")
        self.assertEqual(self.player.run("toggle"), ExitCode.SUCCESS)
        self.assertEqual(self.current, str(self.original))
        self.assertFalse(self.fake.scene_service)
        self.assertEqual(self.player.active(), "")
        self.assertEqual(self.player.run("toggle"), ExitCode.SUCCESS)
        self.assertEqual(self.player.active(), "333")
        self.assertTrue(self.fake.scene_service)

        self.add_video("123")
        self.assertEqual(self.player.run("apply", "123"), ExitCode.SUCCESS)
        self.assertEqual(self.player.active(), "123")
        self.assertEqual(self.player.run("toggle"), ExitCode.SUCCESS)
        self.assertEqual(self.current, str(self.original))
        self.assertEqual(self.player.active(), "")
        # The video target was stored as the restore target for a video switch.
        self.assertFalse(self.fake.suspended)
        self.assertEqual(self.player.run("toggle"), ExitCode.SUCCESS)
        self.assertEqual(self.player.active(), "123")

    def test_static_video_scene_transition_matrix(self):
        video1 = self.add_video("111")
        video2 = self.add_video("222")
        video3 = self.add_video("333")
        self.add_scene("444")
        self.add_scene("555")

        sequence = [
            ("111", "video", str(video1.resolve())),
            ("222", "video", str(video2.resolve())),
            ("444", "scene", str(self.original)),
            ("555", "scene", str(self.original)),
            ("333", "video", str(video3.resolve())),
        ]
        for item_id, kind, target in sequence:
            with self.subTest(item=item_id):
                self.assertEqual(self.player.run("apply", item_id), ExitCode.SUCCESS)
                self.assertEqual(self.player.active(), item_id)
                self.assertEqual(self.player.read_playback()["kind"], kind)
                self.assertEqual(self.current, target)
                if kind == "video":
                    self.assertTrue(self.fake.suspended)
                    self.assertFalse(self.fake.scene_service)
                    self.assertEqual(self.fake.engine, "renderer")
                else:
                    self.assertFalse(self.fake.suspended)
                    self.assertTrue(self.fake.scene_service)
                    self.assertTrue(self.fake.scene_layer)
                    self.assertEqual(self.fake.engine, "shell")

        self.assertEqual(self.player.run("toggle"), ExitCode.SUCCESS)
        self.assertEqual(self.current, str(self.original))
        self.assertEqual(self.player.active(), "")
        self.assertEqual(self.fake.engine, "shell")


class FullscreenModeTests(PlaybackCase):
    def setUp(self):
        super().setUp()
        self.video_frame_patch = patch("core.wallpaper.fullscreen.video_frame")
        self.video_frame = self.video_frame_patch.start()
        self.addCleanup(self.video_frame_patch.stop)
        self.video_frame.side_effect = lambda source, dest: Path(dest).write_bytes(b"poster")
        self.release_patch = patch("core.wallpaper.fullscreen.release_parked_renderer")
        self.release = self.release_patch.start()
        self.addCleanup(self.release_patch.stop)
        scene_options.save(self.state / "scene-options.json", {"fullscreen": "game"})

    def test_game_mode_poster_and_verified_video_resume(self):
        video = self.add_video("123")
        self.active_video("123")
        fullscreen.sync(self.player, True)
        marker = self.player.state / "fullscreen.json"
        self.assertTrue(marker.is_file())
        self.assertEqual(self.current, str(self.state / "game-frame.png"))
        self.assertFalse(self.fake.suspended)
        self.video_frame.assert_called_once()
        self.release.assert_called_once()
        self.assertEqual(self.player.active(), "")
        fullscreen.sync(self.player, True)
        self.video_frame.assert_called_once()
        self.assertTrue(marker.is_file())
        self.assertEqual(self.player.run("status"), ExitCode.SUCCESS)
        self.assertEqual(self.current, str(self.state / "game-frame.png"))
        fullscreen.sync(self.player, False)
        self.assertEqual(self.current, str(video.resolve()))
        self.assertTrue(self.fake.suspended)
        self.assertEqual(self.player.active(), "123")
        self.assertFalse(marker.exists())

    def test_game_mode_scene_poster_and_resume_with_saved_settings(self):
        self.current_config = {
            "fps": 15, "quality": "half",
            "options": {**scene_options.DEFAULTS, "fullscreen": "game"},
        }
        self.add_scene("333")
        self.active_scene("333")
        poster = self.state / "scene-frame.png"
        poster.write_bytes(b"scene-poster")
        fullscreen.sync(self.player, True)
        marker = self.player.state / "fullscreen.json"
        self.assertTrue(marker.is_file())
        self.assertEqual(self.current, str(poster))
        self.assertFalse(self.fake.scene_service)
        self.assertTrue(self.player.static_layers_ready(str(poster)))
        fullscreen.sync(self.player, False)
        self.assertEqual(self.current, str(self.original))
        self.assertTrue(self.fake.scene_service)
        self.assertEqual(self.player.active(), "333")
        self.assertFalse(marker.exists())
        self.assertEqual(self.scene_starts[-1][3], self.current_config)

    def test_history_edit_does_not_restart_parked_scene_on_status(self):
        self.active_scene("333")
        save_state(self.player.playback, dict(self.playback(), history=["333", "123"]))
        fullscreen.sync(self.player, True)
        save_state(self.player.playback, dict(self.playback(), history=["333"]))
        with contextlib.redirect_stdout(io.StringIO()) as output:
            self.assertEqual(self.player.run("status", "--json"), ExitCode.SUCCESS)
        self.assertNotIn("retry", json.loads(output.getvalue()))
        self.assertFalse(self.fake.scene_service)
        fullscreen.sync(self.player, False)
        self.assertEqual(self.player.active(), "333")
        self.assertEqual(self.playback()["history"], ["333"])

    def test_status_keeps_scene_stopped_without_game_poster(self):
        self.add_scene("333")
        self.active_scene("333")
        fullscreen.sync(self.player, True)
        self.assertEqual(self.current, str(self.original))
        starts = len(self.scene_starts)
        for _ in range(2):
            with contextlib.redirect_stdout(io.StringIO()) as output:
                self.assertEqual(self.player.run("status", "--json"), ExitCode.SUCCESS)
            self.assertNotIn("retry", json.loads(output.getvalue()))
            self.assertFalse(self.fake.scene_service)
        self.assertEqual(len(self.scene_starts), starts)
        fullscreen.sync(self.player, False)
        self.assertEqual(self.player.active(), "333")
        self.assertEqual(len(self.scene_starts), starts + 1)

    def test_game_mode_poster_failure_restores_active_wallpaper(self):
        video = self.add_video("123")
        self.active_video("123")
        with patch.object(self.player, "activate_static", side_effect=PlaybackFailed("poster failed")):
            with self.assertRaises(PlaybackFailed):
                fullscreen.sync(self.player, True)
        marker = self.player.state / "fullscreen.json"
        self.assertFalse(marker.exists())
        self.assertEqual(self.current, str(video.resolve()))
        self.assertEqual(self.player.active(), "123")
        self.assertTrue(self.fake.suspended)

    def test_pause_mode_keeps_video_and_paused_state_confirms_active(self):
        scene_options.save(self.state / "scene-options.json", {"fullscreen": "pause"})
        self.active_video("123")
        self.fake.paused = True
        self.fake.render_paused = True
        self.fake.time_pos = 0.0
        self.assertEqual(self.player.active(), "123")
        calls = len(self.background_calls)
        fullscreen.sync(self.player, True)
        fullscreen.sync(self.player, False)
        self.assertEqual(len(self.background_calls), calls)
        self.assertEqual(self.player.active(), "123")
        self.video_frame.assert_not_called()

    def test_continue_mode_pauses_without_changing_background(self):
        scene_options.save(self.state / "scene-options.json", {"fullscreen": "continue"})
        self.active_video("123")
        marker = self.player.state / "fullscreen.json"
        commands = []

        def run(command, **_kwargs):
            commands.append(command)
            return subprocess.CompletedProcess(command, 0)

        info = json.dumps({**self.fake.owe_status(), "always_animate": False}).encode()
        with patch("core.wallpaper.fullscreen.subprocess.check_output", return_value=info), \
             patch("core.wallpaper.fullscreen.subprocess.run", side_effect=run):
            fullscreen.sync(self.player, True)
            self.assertTrue(marker.is_file())
            self.assertEqual(commands, [["owe", "always-animate", "on"]])
            fullscreen.sync(self.player, True)
            self.assertEqual(commands, [["owe", "always-animate", "on"]])
            fullscreen.sync(self.player, False)
        self.assertEqual(commands, [
            ["owe", "always-animate", "on"],
            ["owe", "always-animate", "off"],
        ])
        self.assertFalse(marker.exists())
        self.assertEqual(self.player.active(), "123")

    def test_manual_background_during_game_mode_wins(self):
        self.active_video("123")
        fullscreen.sync(self.player, True)
        marker = self.player.state / "fullscreen.json"
        manual = self.root / "manual.jpg"
        manual.write_bytes(b"manual")
        self.current = str(manual.resolve())
        self.fake.set_media(self.current)
        fullscreen.sync(self.player, False)
        self.assertEqual(self.current, str(manual.resolve()))
        self.assertFalse(marker.exists())
        self.assertEqual(self.player.active(), "")


class CommandAndMessageTests(PlaybackCase):
    def setUp(self):
        super().setUp()
        self.background = self.root / "omarchy/current/background"
        self.background.parent.mkdir(parents=True)
        self.background.symlink_to(self.original)

    def test_background_command_failures_are_classified(self):
        target = self.add_video("123")
        with patch("core.wallpaper.playback.subprocess.run", side_effect=FileNotFoundError("omarchy")):
            with self.assertRaises(OmarchyUnavailable):
                self.player.set_background = backend.Wallpaper.set_background.__get__(self.player)
                self.player.background = self.background
                self.player.current = backend.Wallpaper.current.__get__(self.player)
                self.player.set_background(str(target))
        completed = subprocess.CompletedProcess([], 0)
        with patch("core.wallpaper.playback.subprocess.run", return_value=completed):
            with self.assertRaisesRegex(PlaybackFailed, "background link"):
                self.player.set_background(str(target))
        with self.assertRaises(WallpaperMissing):
            self.player.set_background(str(self.root / "gone.mp4"))

    def test_cli_maps_playback_errors_to_exit_codes(self):
        cases = [
            (PlaybackFailed("not ready"), ExitCode.PLAYBACK_FAILED, "Playback failed: not ready"),
            (OmarchyUnavailable("shell down"), ExitCode.OMARCHY_UNAVAILABLE,
             "Omarchy unavailable: shell down"),
            (WallpaperMissing("gone.mp4"), ExitCode.WALLPAPER_MISSING,
             "Wallpaper missing: gone.mp4"),
        ]
        for error, code, message in cases:
            with self.subTest(error=type(error).__name__):
                stderr = io.StringIO()
                with patch.object(sys, "argv", ["plugin.py", "apply", "123"]), \
                     patch.object(cli, "load_settings", return_value={}), \
                     patch.object(cli.backend, "Wallpaper", side_effect=error), \
                     contextlib.redirect_stderr(stderr):
                    with self.assertRaises(SystemExit) as caught:
                        cli.run()
                self.assertEqual(caught.exception.code, code)
                self.assertIn(message, stderr.getvalue())

    def test_translations_and_widget_cover_new_errors(self):
        expected = ("playbackFailed", "omarchyUnavailable", "wallpaperMissing")
        for language in ("en", "ru"):
            with self.subTest(language=language):
                data = json.loads((ROOT / "i18n" / f"{language}.json").read_text())
                for key in expected:
                    self.assertTrue(isinstance(data.get(key), str) and data[key])
        qml = (ROOT / "Controller.qml").read_text()
        for fragment in ("code === 14", "code === 15", "code === 16",
                         '"playbackFailed"', '"omarchyUnavailable"', '"wallpaperMissing"'):
            self.assertIn(fragment, qml)
        self.assertEqual(int(ExitCode.PLAYBACK_FAILED), 14)
        self.assertEqual(int(ExitCode.OMARCHY_UNAVAILABLE), 15)
        self.assertEqual(int(ExitCode.WALLPAPER_MISSING), 16)


@unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"),
                     "FFmpeg and FFprobe required")
class LocalVideoPlaybackTests(PlaybackCase):
    def make_video(self, name, color="blue"):
        path = Path(name) if Path(name).is_absolute() else self.root / name
        subprocess.run([
            "ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i",
            f"color={color}:s=128x96:d=1", str(path),
        ], check=True)
        return path

    def test_imported_and_optimized_local_video_apply_toggle_reapply(self):
        self.player.item = backend.Wallpaper.item.__get__(self.player)
        source = self.make_video("personal.mp4", "blue")
        key = local.import_video(self.state, str(source))
        self.assertEqual(self.player.run("apply", key), ExitCode.SUCCESS)
        state = self.playback()
        target = Path(state["target"])
        self.assertEqual(state["id"], key)
        self.assertEqual(state["kind"], "video")
        self.assertEqual(state["restore"], str(self.original))
        self.assertTrue(target.is_file())
        self.assertNotEqual(target, source.resolve())
        self.assertEqual(self.player.active(), key)
        self.assertTrue(self.fake.suspended)
        self.assertTrue(source.is_file())
        self.assertEqual(self.player.run("toggle"), ExitCode.SUCCESS)
        self.assertEqual(self.current, str(self.original))
        self.assertEqual(self.player.active(), "")
        self.assertEqual(self.player.run("toggle"), ExitCode.SUCCESS)
        self.assertEqual(self.player.active(), key)
        self.assertEqual(self.current, str(target))
        with patch.object(local, "current_background", return_value=Path(state["target"])):
            with self.assertRaises(ValueError):
                local.remove_video(self.state, key)

        optimized_folder = self.state / "optimized"
        optimized_folder.mkdir(exist_ok=True)
        optimized_source = self.make_video(str(optimized_folder / "Optimized-123.mp4"), "red")
        optimized_key = local.import_video(self.state, str(optimized_source))
        self.assertEqual(self.player.run("apply", optimized_key), ExitCode.SUCCESS)
        optimized_state = self.playback()
        self.assertEqual(optimized_state["id"], optimized_key)
        self.assertNotEqual(Path(optimized_state["target"]), optimized_source.resolve())
        self.assertTrue(Path(optimized_state["target"]).is_file())
        self.assertTrue(optimized_source.is_file())
        self.assertEqual(self.player.active(), optimized_key)
        self.assertEqual(self.player.run("toggle"), ExitCode.SUCCESS)
        self.assertEqual(self.current, str(self.original))
        self.assertEqual(self.player.active(), "")
        self.assertTrue(optimized_source.is_file())


if __name__ == "__main__":
    unittest.main()
