import json
import os
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from core.wallpaper import playback as backend
from fake_desktop import FakeDesktop


class FakeCommands:
    """Stand-in for systemd, Hyprland and the scene renderer."""

    def __init__(self, frame_on_run=False, frame_after_polls=None, stop_after_polls=None):
        self.frame_on_run = frame_on_run
        self.frame_after_polls = frame_after_polls
        self.stop_after_polls = stop_after_polls
        self.active = False
        self.polls = 0
        self.frame = None
        self.run_calls = []
        self.stop_calls = []

    def check_output(self, cmd, **_kwargs):
        self.assert_command(cmd, ["hyprctl", "-j", "monitors"])
        return json.dumps([{"name": "DP-1"}]).encode()

    def run(self, cmd, **_kwargs):
        if cmd[0] == "systemd-run":
            self.run_calls.append(cmd)
            self.frame = Path(cmd[cmd.index("--screenshot") + 1])
            self.active = True
            if self.frame_on_run:
                self.frame.write_bytes(b"frame")
            return subprocess.CompletedProcess(cmd, 0)
        if cmd[:4] == ["systemctl", "--user", "is-active", "--quiet"]:
            self.polls += 1
            if self.frame_after_polls is not None and self.polls >= self.frame_after_polls:
                self.frame.write_bytes(b"frame")
            if self.stop_after_polls is not None and self.polls >= self.stop_after_polls:
                self.active = False
            return subprocess.CompletedProcess(cmd, 0 if self.active else 3)
        if cmd[:3] == ["systemctl", "--user", "kill"]:
            self.kill_call = cmd
            return subprocess.CompletedProcess(cmd, 0)
        if cmd[:3] == ["systemctl", "--user", "stop"]:
            self.stop_calls.append(cmd)
            self.active = False
            return subprocess.CompletedProcess(cmd, 0)
        raise AssertionError(f"Unexpected command: {cmd}")

    def assert_command(self, actual, expected):
        if actual != expected:
            raise AssertionError(f"Unexpected command: {actual!r}")


class SceneStartupTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.wallpaper = backend.Wallpaper({}, desktop=FakeDesktop())
        self.wallpaper.startup_interval = 0
        for name in ("poll_interval", "video_timeout", "transition_timeout",
                     "layer_timeout", "reconcile_timeout", "background_timeout"):
            setattr(self.wallpaper, name, 0)
        environment = patch.dict(os.environ, {
            "XDG_RUNTIME_DIR": str(self.root),
            "WAYLAND_DISPLAY": "wayland-test",
            "HYPRLAND_INSTANCE_SIGNATURE": "hyprland-test",
        })
        environment.start()
        self.addCleanup(environment.stop)

    def start(self, fake, config=None):
        with patch("core.wallpaper.playback.subprocess.run", side_effect=fake.run), \
             patch("core.wallpaper.playback.subprocess.check_output", side_effect=fake.check_output):
            return self.wallpaper.start_scene("/scene", "renderer", "/assets", config)

    def test_distinct_renderer_arguments_and_fallback(self):
        fake = FakeCommands(frame_on_run=True)
        fake.check_output = lambda *args, **kwargs: json.dumps(
            [{"name": "DP-1"}, {"name": "DP-2"}, {"name": "DP-3"}]).encode()
        self.wallpaper.item = lambda key: {"kind": "scene", "dir": "/scene/" + key}
        self.start(fake, {"fps": 30, "quality": "full", "options": {},
                          "layout": {"DP-1": "333", "DP-2": "444"}})
        cmd = fake.run_calls[0]
        self.assertEqual([cmd[i+1:i+4] for i, value in enumerate(cmd) if value == "--screen-root"],
                         [["DP-1", "--bg", "/scene/333"],
                          ["DP-2", "--bg", "/scene/444"],
                          ["DP-3", "--bg", "/scene"]])
        self.assertEqual(cmd[-1], "/scene")

    def test_rejects_unsupported_options_before_stopping_scene(self):
        (self.root / "render-settings.json").write_text(json.dumps({"fps": 15, "quality": "half"}))
        self.wallpaper.item = lambda _id: {"kind": "scene"}
        self.wallpaper.scene_tools = lambda: ("renderer", "/assets")
        self.wallpaper.current = lambda: str(self.root / "background.png")
        (self.root / "background.png").write_bytes(b"background")
        self.wallpaper.active = lambda: ""
        with patch("core.wallpaper.renderer.state_dir", return_value=self.root), \
             patch("core.wallpaper.renderer.subprocess.run", return_value=subprocess.CompletedProcess([], 0, stdout="--fps", stderr="")), \
             patch.object(self.wallpaper, "stop_scene") as stop:
            from core.wallpaper.renderer import UnsupportedRendererOptions
            with self.assertRaises(UnsupportedRendererOptions):
                self.wallpaper.apply("123")
            stop.assert_not_called()

    def test_accepts_supported_scene_options(self):
        (self.root / "render-settings.json").write_text(json.dumps({"fps": 15, "quality": "half"}))
        with patch("core.wallpaper.renderer.state_dir", return_value=self.root), \
             patch("core.wallpaper.renderer.subprocess.run", return_value=subprocess.CompletedProcess([], 0, stdout="--fps --resolution", stderr="")):
            self.wallpaper.validate_scene_options("renderer")

    def test_renderer_ipc_has_timeouts(self):
        fake = FakeCommands(frame_on_run=True)
        with patch("subprocess.run", side_effect=fake.run) as run, \
                patch("subprocess.check_output", side_effect=fake.check_output) as query:
            self.wallpaper.start_scene("/scene", "renderer", "/assets")
            self.wallpaper.stop_scene()
        for call in run.call_args_list + query.call_args_list:
            self.assertGreater(call.kwargs.get("timeout", 0), 0, call.args)

    def test_start_succeeds_when_renderer_stays_active(self):
        fake = FakeCommands(frame_after_polls=2)

        self.start(fake)

        self.assertTrue(fake.active)
        self.assertEqual(fake.stop_calls, [])
        self.assertGreater(fake.polls, 1)

    def test_selected_fps_and_quality_reach_renderer(self):
        fake = FakeCommands(frame_on_run=True)
        with patch("core.wallpaper.renderer.state_dir", return_value=self.root):
            (self.root / "render-settings.json").write_text(json.dumps({"fps": 60, "quality": "quarter"}))
            self.start(fake)
        cmd = fake.run_calls[0]
        self.assertEqual(cmd[cmd.index("--fps") + 1], "60")
        self.assertEqual(cmd[cmd.index("--resolution") + 1], "quarter")

    def test_explicit_config_is_used_instead_of_files(self):
        fake = FakeCommands(frame_on_run=True)
        (self.root / "render-settings.json").write_text(json.dumps({"fps": 15, "quality": "quarter"}))
        (self.root / "scene-options.json").write_text(json.dumps({"msaa": "x8"}))
        config = {"fps": 60, "quality": "full", "options": {"msaa": "x2"}}

        with patch("core.wallpaper.renderer.state_dir", return_value=self.root):
            self.start(fake, config)

        cmd = fake.run_calls[0]
        self.assertEqual(cmd[cmd.index("--fps") + 1], "60")
        self.assertNotIn("--resolution", cmd)
        self.assertEqual(cmd[cmd.index("--msaa") + 1], "x2")

    def test_battery_pause_is_enabled_after_first_frame(self):
        fake = FakeCommands(frame_on_run=True)
        (self.root / "scene-options.json").write_text(json.dumps({"battery": "pause"}))
        with patch("core.wallpaper.renderer.state_dir", return_value=self.root):
            self.start(fake)
        self.assertNotIn("--pause-on-battery", fake.run_calls[0])
        self.assertIn("--control-file", fake.run_calls[0])
        self.assertEqual((self.root / "renderer-control").read_text(), "fps-battery=0\n")
        self.assertIn("--signal=USR1", fake.kill_call)

    def test_start_fails_when_service_is_stopped_when_frame_appears(self):
        fake = FakeCommands(frame_on_run=True, stop_after_polls=1)

        with self.assertRaisesRegex(RuntimeError, "Renderer stopped"):
            self.start(fake)

        self.assertFalse(fake.active)
        self.assertEqual(fake.stop_calls, [])

    def test_start_fails_when_service_stops_during_settle_window(self):
        fake = FakeCommands(frame_on_run=True, stop_after_polls=2)

        with self.assertRaisesRegex(RuntimeError, "Renderer stopped"):
            self.start(fake)

        self.assertFalse(fake.active)
        self.assertEqual(fake.stop_calls, [])

    def test_start_fails_when_renderer_stops_before_frame(self):
        fake = FakeCommands(stop_after_polls=1)

        with self.assertRaisesRegex(RuntimeError, "Renderer stopped"):
            self.start(fake)

        self.assertFalse(fake.active)
        self.assertEqual(fake.stop_calls, [])

    def test_start_fails_when_frame_does_not_appear(self):
        fake = FakeCommands()

        with self.assertRaisesRegex(RuntimeError, "timed out"):
            self.start(fake)

        self.assertFalse(fake.active)

    def test_failed_start_stops_active_service(self):
        fake = FakeCommands()

        with self.assertRaises(RuntimeError):
            self.start(fake)

        self.assertEqual(len(fake.stop_calls), 1)
        self.assertFalse(fake.active)

    def test_systemd_run_error_cleans_up_started_service(self):
        class StartFails(FakeCommands):
            def run(self, cmd, **kwargs):
                if cmd[0] == "systemd-run":
                    self.active = True
                    raise subprocess.CalledProcessError(1, cmd)
                return super().run(cmd, **kwargs)

        fake = StartFails()
        with self.assertRaises(subprocess.CalledProcessError):
            self.start(fake)
        self.assertEqual(len(fake.stop_calls), 1)
        self.assertFalse(fake.active)


if __name__ == "__main__":
    unittest.main()
