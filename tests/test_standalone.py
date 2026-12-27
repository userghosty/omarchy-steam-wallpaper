import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from core import hyprland
from core.files import lock_file, write_bytes
from core.wallpaper import fullscreen, video
from core.wallpaper.playback import Wallpaper
from core.wallpaper.state import save_state


class StandaloneTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        env = patch.dict(os.environ, HOME=temp.name, XDG_STATE_HOME=temp.name,
                         XDG_CONFIG_HOME=temp.name, LWM_DESKTOP="hyprland",
                         HYPRLAND_INSTANCE_SIGNATURE="fake", WAYLAND_DISPLAY="wayland-fake")
        env.start()
        self.addCleanup(env.stop)
        self.player = Wallpaper({})
        self.player.state.mkdir()
        self.source = self.root / "foo #1.mp4"
        self.source.touch()
        self.player.item = lambda key: {"kind": "video", "file": str(self.source)}

    def test_scene_preset_properties_and_gaming_resume_on_hyprland(self):
        player = self.player
        state = player.state
        save_state(state / "scene-options.json", {"fullscreen": "game"})
        save_state(state / "render-overrides.json", {"123": {"fps": 15, "quality": "half"}})
        save_state(state / "scene-properties.json", {"123": {"speed": "2"}})
        poster = state / "scene-frame.png"
        poster.touch()
        player.item = lambda key: {"kind": "scene", "dir": "/scene"}
        player.scene_tools = lambda: ("renderer", "assets")
        current = ""
        starts = []

        def start(path, renderer, assets, config):
            starts.append(config)

        def background(value):
            nonlocal current
            current = str(value)

        player.current = lambda: current
        player.set_background = background
        player.start_scene = start
        player.validate_scene_options = lambda *args: None
        player.scene_active = lambda: current == "@scene"
        player.stop_scene = lambda: None
        with patch("subprocess.run", side_effect=AssertionError("unexpected external service")):
            self.assertEqual(player.run("apply", "123"), 0)
            self.assertEqual(player.active(), "123")
            self.assertEqual(starts[0]["properties"], {"speed": "2"})
            self.assertEqual((starts[0]["fps"], starts[0]["quality"]), (15, "half"))
            fullscreen.sync(player, True)
            self.assertEqual(current, str(poster))
            fullscreen.sync(player, False)
            self.assertEqual(current, "@scene")
            self.assertEqual(starts, [starts[0], starts[0]])
            self.assertEqual(player.active(), "123")

    def test_layout_uses_filtered_outputs_and_checks_session_before_changes(self):
        from core.wallpaper import monitor_layout
        player = self.player
        player.item = lambda key: {"kind": "scene", "dir": "/scene/" + key}
        save_state(player.playback, {"session": "a" * 16})
        with patch.object(hyprland, "outputs", return_value=["A", "B"]), \
             patch.object(hyprland, "active", return_value=True):
            self.assertEqual(monitor_layout.settings(player)["monitors"], ["A", "B"])
            with self.assertRaisesRegex(RuntimeError, "another Hyprland"):
                monitor_layout.apply(player, {"A": "123", "B": "456"})
        self.assertFalse((player.state / "monitor-layout.json").exists())

    def test_cache_cleanup_keeps_non_media_and_external_links(self):
        cache = self.player.state / "video-cache"
        cache.mkdir()
        (cache / "note.txt").write_text("keep")
        (cache / "link.mp4").symlink_to(self.source)
        (cache / "unused.mp4").touch()
        self.assertEqual(video.clean_cache(self.player.state)["freedFiles"], 1)
        self.assertTrue((cache / "link.mp4").is_symlink())
        self.assertEqual((cache / "note.txt").read_text(), "keep")

    def test_isolated_library_without_desktop_tools(self):
        launcher = Path(__file__).resolve().parents[1] / "linux-live-wallpaper"
        result = subprocess.run([sys.executable, launcher, "list"], check=True, capture_output=True,
                                env={"HOME": str(self.root), "PATH": ""})
        self.assertEqual(result.stdout.strip(), b"[]")

    def test_two_outputs_ignore_disabled_and_mirrored(self):
        data = b'[{"name":"A"},{"name":"B"},{"name":"C","disabled":true},{"name":"D","mirrorOf":"A"}]'
        with patch("subprocess.check_output", return_value=data):
            self.assertEqual(hyprland.outputs(), ["A", "B"])

    def test_failed_service_query_is_not_inactive(self):
        with patch("subprocess.run", return_value=subprocess.CompletedProcess([], 1)):
            with self.assertRaises(RuntimeError):
                hyprland.active("test.service")

    def test_apply_toggle_and_rollback_without_a_theme(self):
        units = set()
        commands = []

        def run(cmd, **kwargs):
            commands.append(cmd)
            if cmd[0] == "systemd-run":
                units.add(cmd[cmd.index("--unit") + 1])
            elif cmd[:3] == ["systemctl", "--user", "stop"]:
                units.remove(cmd[-1])
            else:
                self.assertEqual(cmd[:3], ["systemctl", "--user", "is-active"])
            return subprocess.CompletedProcess(cmd, 0 if cmd[-1] in units else 4)

        with patch("subprocess.run", side_effect=run), patch.object(hyprland, "outputs", return_value=["A"]):
            self.assertEqual(self.player.run("apply", "123"), 0)
            self.assertEqual(self.player.active(), "123")
            self.assertIn("--setenv=LWM_SOURCE=" + self.source.as_uri(), next(c for c in commands if c[0] == "systemd-run"))
            self.assertEqual(units, {self.player.desktop.media})
            with patch("core.wallpaper.playback.save_state", side_effect=OSError("disk")):
                with self.assertRaises(OSError):
                    self.player.run("apply", "456")
            self.assertEqual(self.player.active(), "123")
            self.assertEqual(self.player.run("toggle"), 0)
            self.assertFalse(units)
            self.assertFalse(self.player.background.is_symlink())

    def test_pause_resume_once_and_no_owe(self):
        save_state(self.player.playback, {"target": str(self.source), "kind": "video", "id": "123"})
        with patch.object(self.player, "current", return_value=str(self.source)), \
             patch.object(self.player.desktop, "pause") as pause, patch("subprocess.run") as run:
            for visible in (True, True, False, False):
                fullscreen.sync(self.player, visible)
            self.assertEqual([call.args for call in pause.call_args_list], [(True,), (False,)])
            run.assert_not_called()

    def test_second_session_cannot_replace_live_selection(self):
        save_state(self.player.playback, {"session": "a" * 16})
        with patch.object(hyprland, "active", return_value=True), patch("subprocess.run") as run:
            with self.assertRaisesRegex(RuntimeError, "another Hyprland"):
                self.player.run("apply", "123")
            fullscreen.sync(self.player, False)
            run.assert_not_called()

    def test_lock_contention(self):
        with video.state_lock(self.player.state):
            self.assertNotEqual(self.player.run("apply", "123"), 0)
            with self.assertRaises(video.CacheBusy):
                fullscreen.sync(self.player, False)

    def test_linked_lock_cache_and_control_file(self):
        path = self.player.state / "lock"
        path.symlink_to(self.source)
        with self.assertRaises(OSError):
            lock_file(path)
        write_bytes(path, b"control")
        self.assertEqual(self.source.read_bytes(), b"")
        (self.player.state / "video-cache").symlink_to(self.root)
        with self.assertRaises(ValueError):
            video.clean_cache(self.player.state)
        self.assertTrue(self.source.exists())
