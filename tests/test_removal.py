import fcntl
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from core.files import lock_file
from core.steam import downloads, library, queue
from core.steam.removal import remove
from core.wallpaper import collections, playlist, schedule
from core.wallpaper.playback import Wallpaper
from core.wallpaper.state import read_state, save_state
from core.wallpaper.video import cache_key


class RemovalTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        home = Path(tmp.name)
        env = patch.dict(os.environ, HOME=str(home), XDG_STATE_HOME=str(home / "state"),
                         XDG_DATA_HOME=str(home / "data"), LWM_DESKTOP="omarchy")
        env.start()
        self.addCleanup(env.stop)
        self.player = Wallpaper({})
        self.state = self.player.state
        self.apps = self.state / "steamapps"
        self.folder = self.apps / "workshop/content/431960/42"
        self.install()

    def install(self):
        self.folder.mkdir(parents=True)
        save_state(self.folder / "project.json", dict(type="video", title="Rain", file="rain.mp4"))
        self.source = self.folder / "rain.mp4"
        self.source.write_bytes(b"video")

    def delete(self):
        preview = remove(self.player, "42")
        self.assertEqual(preview["title"], "Rain")
        return remove(self.player, "42", preview["token"])

    def test_cache_favorites_and_reinstall(self):
        info = self.source.stat()
        key = cache_key([str(self.source), info.st_size, info.st_mtime_ns, 30, "full"])
        cache = self.state / "video-cache"
        cache.mkdir()
        copy = cache / (key + ".mp4")
        copy.write_bytes(b"copy")
        other = cache / "other.mp4"
        other.touch()
        save_state(self.state / "favorites.json", ["42"])
        size = sum(p.stat().st_size for p in self.folder.iterdir()) + 4
        self.assertEqual(self.delete()["bytes"], size)
        self.assertFalse(copy.exists())
        self.assertTrue(other.exists())
        self.assertEqual(read_state(self.state / "favorites.json"), ["42"])
        self.assertFalse(library.items([self.apps]))
        self.assertTrue(downloads.installed([self.apps], "42"))
        self.install()
        self.assertEqual(downloads.installed([self.apps], "42"), 0)

    def test_protected(self):
        for key in ("../42", "local-42"):
            with self.assertRaises(ValueError):
                remove(self.player, key)
        with lock_file(self.state / "download.lock") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            with self.assertRaises(BlockingIOError):
                self.delete()
        queue.update(self.state, ["enqueue", "42", "Rain"])
        with self.assertRaises(ValueError):
            self.delete()
        self.assertTrue(self.source.exists())

    def test_changed_link_and_import(self):
        token = remove(self.player, "42")["token"]
        self.source.write_bytes(b"changed")
        with self.assertRaises(ValueError):
            remove(self.player, "42", token)
        link = self.folder / "escape"
        link.symlink_to(self.state)
        with self.assertRaises(ValueError):
            self.delete()
        link.unlink()
        (self.state / "videos").mkdir()
        save_state(self.state / "videos/local-x.json", {"file": str(self.source)})
        with self.assertRaises(ValueError):
            self.delete()
        self.assertTrue(self.source.exists())

    def test_shared_alias_to_managed_storage(self):
        (Path.home() / "Steam").symlink_to(self.state)
        with self.assertRaises(ValueError):
            self.delete()
        self.assertTrue(self.source.exists())

    def test_shared_library(self):
        external = Path.home() / "Steam/steamapps"
        external.parent.mkdir()
        self.apps.rename(external)
        self.apps.symlink_to(external)
        with self.assertRaises(ValueError):
            self.delete()
        self.assertTrue(self.source.exists())

    def test_layout_game(self):
        layout = {"DP-1": "11", "DP-2": "42"}
        playback = dict(id="11", kind="scene", scene=dict(layout=layout), target="@scene")
        save_state(self.player.playback, playback)
        save_state(self.state / "monitor-layout.json", layout)
        save_state(self.state / "fullscreen.json", dict(mode="game", playback=playback, poster="still"))
        with patch.object(self.player, "static_background", return_value="still"), \
                patch.object(self.player, "activate_static") as stop:
            self.delete()
            stop.assert_called_once_with("still")
        self.assertFalse((self.state / "fullscreen.json").exists())
        self.assertEqual(read_state(self.state / "monitor-layout.json"), {"DP-1": "11"})
        self.assertFalse(self.player.read_playback().get("id"))

    def test_playlist_and_schedule_skip_deleted(self):
        collections.update(self.state, ["create", "Night", "42"])
        playlist.settings(self.state, ["Night", "ordered", "5"])
        schedule.settings(self.state, ["set", "00:00", "wallpaper", "42"])
        self.delete()
        with patch.object(self.player, "apply") as apply, \
                patch.object(playlist, "fullscreen_visible", return_value=False), \
                patch.object(schedule, "fullscreen_visible", return_value=False):
            playlist.tick(self.player)
            schedule.settings(self.state, ["on"])
            schedule.tick(self.player)
            apply.assert_not_called()
        self.assertEqual(collections.update(self.state, [])[0]["ids"], ["42"])

    def test_standalone_active_video(self):
        self.player.omarchy = False
        save_state(self.player.playback, dict(id="42", target=str(self.source)))
        with patch.object(self.player, "check_session"), \
                patch.object(self.player, "current", side_effect=[str(self.source), ""]), \
                patch.object(self.player, "static_background", return_value=""), \
                patch.object(self.player, "activate_static") as stop:
            self.delete()
            stop.assert_called_once_with("")
        self.assertFalse(self.player.read_playback().get("id"))

    def test_failed_switch_preserves_files(self):
        save_state(self.player.playback, dict(id="42", target=str(self.source)))
        with patch.object(self.player, "current", return_value=str(self.source)), \
                patch.object(self.player, "static_background", return_value="still"), \
                patch.object(self.player, "activate_static", side_effect=RuntimeError):
            with self.assertRaises(RuntimeError):
                self.delete()
        self.assertTrue(self.source.exists())
