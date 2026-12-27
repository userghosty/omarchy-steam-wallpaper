"""Shared-profile regression tests with private state and no live renderer."""

import json
import os
import select
import shutil
import signal
import time
import subprocess
import sys
import tempfile
import unittest
from datetime import datetime
from pathlib import Path
from unittest.mock import Mock, patch

from check_v2_upgrade import interrupt_profile
from core.errors import ExitCode
from core.steam import queue
from core.wallpaper import collections, fullscreen, playlist, schedule
from core.wallpaper.state import CacheBusy, read_state, save_state, state_lock


ROOT = Path(__file__).resolve().parents[1]


class ControllerTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        home = Path(folder.name)
        self.env = dict(HOME=str(home), PATH=os.defpath, XDG_STATE_HOME=str(home),
                        PYTHONDONTWRITEBYTECODE="1", LWM_DESKTOP="omarchy")
        self.state = home / "omarchy/kaba4ok.live-wallpaper"
        self.state.mkdir(parents=True)
        self.changes = []
        self.players = [Mock(state=self.state), Mock(state=self.state)]
        for player in self.players:
            player.active.side_effect = lambda: self.changes[-1] if self.changes else ""
            player.item.return_value = {"kind": "video"}
            player.apply.side_effect = lambda key, **kwargs: self.changes.append(key) or 0

    def cli(self, name, *args):
        return subprocess.run([sys.executable, ROOT / name, *args], env=self.env,
                              capture_output=True, timeout=8, text=True)

    def test_two_playlist_timers_cannot_skip_a_track(self):
        collections.update(self.state, ["create", "Demo", "1"])
        collections.update(self.state, ["add", "Demo", "2"])
        playlist.settings(self.state, ["Demo", "ordered", "1"])
        with patch.object(playlist, "fullscreen_visible", return_value=False), patch("time.time") as clock:
            clock.return_value = 1000
            playlist.tick(self.players[0])
            clock.return_value = 1001
            playlist.tick(self.players[1])
            self.assertEqual(self.changes, ["1"])
            clock.return_value = 1061
            playlist.tick(self.players[1])
            self.assertEqual(self.changes, ["1", "2"])

    def test_one_schedule_slot_for_two_controllers(self):
        schedule.settings(self.state, ["set", "08:00", "wallpaper", "123"])
        schedule.settings(self.state, ["on"])
        with patch.object(schedule, "fullscreen_visible", return_value=False):
            for player in self.players:
                schedule.tick(player, datetime(2026, 12, 28, 8, 15))
        self.assertEqual(self.changes, ["123"])

    def test_scene_writer_respects_playback_transaction(self):
        with state_lock(self.state):
            for launcher in ("plugin.py", "linux-live-wallpaper"):
                result = self.cli(launcher, "scene-options", '{"fullscreen":"game"}')
                self.assertEqual(result.returncode, ExitCode.BUSY)
        self.assertFalse((self.state / "scene-options.json").exists())

    def test_dead_writer_releases_lock_and_preserves_profile(self):
        save_state(self.state / "scene-options.json", {"fullscreen": "game"})
        save_state(self.state / "render-settings.json", {"fps": 30, "quality": "full"})
        interrupt_profile(self.env, self.state)
        mode = json.loads(self.cli("plugin.py", "scene-options").stdout)["fullscreen"]
        fps = json.loads(self.cli("linux-live-wallpaper", "render-settings").stdout)["fps"]
        self.assertEqual((mode, fps), ("game", 30))
        with state_lock(self.state):
            pass

    def test_stale_download_cannot_finish_a_different_head(self):
        for key in ("1", "2"):
            queue.update(self.state, ["enqueue", key, key])
        queue.finish(self.state, "1", ExitCode.SUCCESS)
        queue.finish(self.state, "1", ExitCode.FAILURE)
        self.assertTrue(queue.ready(self.state, "2"))

    def test_lock_contention_does_not_leak_descriptors(self):
        with state_lock(self.state):
            before = len(os.listdir("/proc/self/fd"))
            for _ in range(100):
                with self.assertRaises(CacheBusy), state_lock(self.state):
                    pass
            self.assertEqual(len(os.listdir("/proc/self/fd")), before)

    def test_stale_settings_dialog_cannot_replace_newer_values(self):
        old = json.loads(self.cli("plugin.py", "render-settings", "--profile").stdout)
        data = {"expected": old, "options": {"fullscreen": "game"}, "configured": True,
                "fps": "15", "quality": "half"}
        self.assertEqual(self.cli("linux-live-wallpaper", "save-playback", json.dumps(data)).returncode, 0)
        data["fps"] = "60"
        self.assertEqual(self.cli("plugin.py", "save-playback", json.dumps(data)).returncode, ExitCode.BUSY)
        self.assertEqual(read_state(self.state / "render-settings.json")["fps"], 15)

    def test_two_resident_controllers_follow_atomic_replacements(self):
        if not shutil.which("qs", path=os.defpath):
            self.skipTest("Quickshell required")
        home = Path(self.env["HOME"])
        (home / ".local/state/omarchy/current").mkdir(parents=True)
        runtime = home / "run"
        runtime.mkdir(mode=0o700)
        env = dict(self.env, XDG_RUNTIME_DIR=str(runtime), QT_QPA_PLATFORM="offscreen",
                   QT_QUICK_BACKEND="software", LANG="C.UTF-8")
        logs = []
        processes = []

        def wait_for(*messages):
            deadline = time.monotonic() + 8
            while time.monotonic() < deadline:
                if any(p.poll() is not None for p in processes):
                    break
                if all(all(msg in log.read_text() for msg in messages) for log in logs):
                    return
                time.sleep(0.05)
            self.fail([log.read_text()[-900:] for log in logs])

        def seed(key):
            save_state(self.state / "playlist.json", {"name": "Demo" + key, "minutes": 60})
            save_state(self.state / "schedule.json", {"entries": {key: {}}, "enabled": False})
            save_state(self.state / "download-queue.json",
                       {"jobs": [{"itemId": key, "title": key}], "paused": True, "error": 3})
            save_state(self.state / "playback.json", {"history": ["1"] * int(key)})

        try:
            for mode in ("bar", "standalone"):
                folder = home / mode
                folder.mkdir()
                for name in ("Commons", "Ui", "core", "ui", "i18n"):
                    shutil.copytree(ROOT / name, folder / name)
                for name in ("Controller.qml", "plugin.py"):
                    shutil.copy(ROOT / name, folder)
                shutil.copy(ROOT / "tests/qs/controllers.qml", folder / "shell.qml")
                logs.append(folder / "output")
                with logs[-1].open("w") as out:
                    processes.append(subprocess.Popen(["qs", "--no-color", "-n", "-p", str(folder)],
                                     env=dict(env, TEST_MODE=mode), stdout=out, stderr=subprocess.STDOUT))
            wait_for("controller-ready", "playlist-state off", "schedule-state 0")
            time.sleep(0.7)
            seed("1")
            wait_for("playlist-state Demo1", "queue-head 1", "history-size 1", "schedule-state 1")
            seed("2")
            save_state(self.state / "schedule.json", {"entries": {"1": {}, "2": {}}, "enabled": False})
            wait_for("playlist-state Demo2", "queue-head 2", "history-size 2", "schedule-state 2")
            bar = processes[0]
            watches = []
            if shutil.which("inotifywait", path=os.defpath) and hasattr(os, "pidfd_open"):
                children = Path(f"/proc/{bar.pid}/task/{bar.pid}/children")
                for pid in children.read_text().split():
                    try:
                        fd = os.pidfd_open(int(pid))
                        self.addCleanup(os.close, fd)
                        if Path(f"/proc/{pid}/comm").read_text().strip() == "inotifywait":
                            watches.append(fd)
                    except (FileNotFoundError, ProcessLookupError):
                        continue
                self.assertEqual(len(watches), 1)
            bar.kill()
            bar.wait(timeout=4)
            for fd in watches:
                if not select.select([fd], [], [], 3)[0]:
                    signal.pidfd_send_signal(fd, signal.SIGTERM)
                    self.fail("Background watcher survived its controller")
            processes.pop(0)
            logs.pop(0)
            seed("3")
            wait_for("playlist-state Demo3", "queue-head 3", "history-size 3")
        finally:
            for process in processes:
                if process.poll() is None:
                    process.terminate()
                try:
                    process.wait(timeout=4)
                except subprocess.TimeoutExpired:
                    process.kill()
                    process.wait()

    def test_interrupted_pause_is_retried_exactly_once(self):
        player = self.players[0]
        self.changes.append("123")
        player.desktop.session = "session"
        player.current.return_value = "movie.mp4"
        player.read_playback.return_value = {"id": "123", "target": "movie.mp4", "kind": "video"}
        with patch.dict(os.environ, LWM_DESKTOP="hyprland"):
            player.desktop.pause.side_effect = SystemExit(77)
            with self.assertRaises(SystemExit):
                fullscreen.sync(player, True)
            player.desktop.pause.reset_mock(side_effect=True)
            fullscreen.sync(player, True)
            fullscreen.sync(player, True)
            player.desktop.pause.assert_called_once_with(True)
            fullscreen.sync(player, False)
            player.desktop.pause.assert_called_with(False)

    def test_killed_scene_after_poster_switch_is_parked_on_retry(self):
        player = self.players[0]
        self.changes.append("123")
        player.desktop.session = "session"
        poster = self.state / "scene-frame.png"
        poster.touch()
        player.current.return_value = "@scene"
        player.read_playback.return_value = {"id": "123", "target": "@scene", "kind": "scene",
                                             "scene": {"options": {"fullscreen": "game"}}}
        save_state(self.state / "scene-options.json", {"fullscreen": "game"})

        def crash(path):
            player.current.return_value = str(path)
            raise SystemExit(77)

        with patch.dict(os.environ, LWM_DESKTOP="hyprland"):
            player.set_background.side_effect = crash
            with self.assertRaises(SystemExit):
                fullscreen.sync(player, True)
            fullscreen.sync(player, True)
            fullscreen.sync(player, True)
            player.stop_scene.assert_called_once()

    def test_explicit_hyprland_profile_cannot_replace_live_omarchy(self):
        home = Path(self.env["HOME"])
        current = home / ".local/state/omarchy/current"
        current.mkdir(parents=True)
        video = home / "original.mp4"
        video.touch()
        (current / "background").symlink_to(video)
        save_state(self.state / "playback.json", {"id": "42", "kind": "video", "target": str(video)})
        self.env.update(LWM_DESKTOP="hyprland", HYPRLAND_INSTANCE_SIGNATURE="test",
                        WAYLAND_DISPLAY="wayland-fake", XDG_RUNTIME_DIR=str(home), PATH=str(home))
        result = self.cli("linux-live-wallpaper", "apply", "123")
        self.assertEqual(result.returncode, ExitCode.BUSY, result.stderr)

    def test_controller_death_releases_renderer_and_state_locks(self):
        from core.hyprland import renderer_access

        home = self.env["HOME"]
        self.env.update(XDG_RUNTIME_DIR=home, HYPRLAND_INSTANCE_SIGNATURE="fake",
                        WAYLAND_DISPLAY="wayland-fake")
        code = """
import signal
from core.hyprland import renderer_access
from core.paths import state_dir
from core.wallpaper.state import state_lock
with renderer_access(True), state_lock(state_dir()):
    print('ready', flush=True)
    signal.pause()
"""
        with subprocess.Popen([sys.executable, "-c", code], cwd=ROOT, env=self.env,
                              stdout=subprocess.PIPE, text=True) as process:
            try:
                self.assertTrue(select.select([process.stdout], [], [], 5)[0])
                self.assertEqual(process.stdout.readline().strip(), "ready")
                with patch.dict(os.environ, self.env, clear=True):
                    with self.assertRaises(CacheBusy), renderer_access(False):
                        pass
                    with self.assertRaises(CacheBusy), state_lock(self.state):
                        pass
            finally:
                process.kill()
                process.wait(timeout=5)
        with patch.dict(os.environ, self.env, clear=True), patch("core.hyprland.active", return_value=False):
            with renderer_access(False), state_lock(self.state):
                pass

    def test_both_entry_points_update_one_download_queue(self):
        from concurrent.futures import ThreadPoolExecutor

        def enqueue(index):
            entry = ("plugin.py", "linux-live-wallpaper")[index % 2]
            return self.cli(entry, "download-queue", "enqueue", str(index % 5 + 1), "title").returncode

        with ThreadPoolExecutor(4) as pool:
            self.assertEqual(list(pool.map(enqueue, range(10))), [0] * 10)
        jobs = queue.load(self.state / "download-queue.json")["jobs"]
        self.assertCountEqual([row["itemId"] for row in jobs], ["1", "2", "3", "4", "5"])

    def test_fullscreen_is_sampled_inside_renderer_transaction(self):
        def sample():
            with self.assertRaises(CacheBusy), state_lock(self.state):
                pass
            return False

        self.players[0].read_playback.return_value = {}
        with patch.object(fullscreen, "fullscreen_visible", side_effect=sample) as query:
            fullscreen.sync(self.players[0])
        query.assert_called_once()
