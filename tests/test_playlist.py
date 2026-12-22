import tempfile
import unittest
from pathlib import Path
from unittest.mock import ANY, Mock, patch

from core.wallpaper import collections, playlist


class PlaylistTests(unittest.TestCase):
    def test_rotation_and_fullscreen(self):
        with tempfile.TemporaryDirectory() as directory:
            state = Path(directory)
            collections.update(state, ["create", "Night", "1"])
            collections.update(state, ["add", "Night", "2"])
            playlist.settings(state, ["Night", "ordered", "5"])
            player = Mock(state=state)
            player.active.return_value = "1"
            player.item.return_value = {"kind": "video"}
            player.apply.return_value = 0
            with patch.object(playlist, "fullscreen_visible", return_value=True):
                playlist.tick(player)
                player.apply.assert_not_called()
            with patch.object(playlist, "fullscreen_visible", return_value=False):
                playlist.tick(player)
                player.apply.assert_called_once_with("2", guard=ANY)
                playlist.settings(state, ["off"])
                playlist.tick(player)
                player.apply.assert_called_once()


    def test_explicit_start_from_static_background(self):
        with tempfile.TemporaryDirectory() as directory:
            state = Path(directory)
            collections.update(state, ["create", "Night", "1"])
            playlist.settings(state, ["Night", "ordered", "5"])
            player = Mock(state=state)
            player.active.return_value = ""
            player.item.return_value = {"kind": "video"}
            player.apply.return_value = 0
            with patch.object(playlist, "fullscreen_visible", return_value=False):
                playlist.tick(player)
                player.apply.assert_called_once_with("1", guard=ANY)
                self.assertFalse(playlist.settings(state, [])["start"])
                playlist.tick(player)
                player.apply.assert_called_once()
