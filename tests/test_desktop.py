import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from core.wallpaper.playback import Wallpaper


class OmarchyContract(unittest.TestCase):
    def test_setter_and_theme_fallback(self):
        with tempfile.TemporaryDirectory() as home, patch.dict(os.environ, {"HOME": home, "PATH": home}):
            player = Wallpaper({})
            theme = player.background.parent / "theme/backgrounds"
            theme.mkdir(parents=True)
            with self.assertRaises(RuntimeError):
                player.static_background("")
            image = theme / "test image.png"
            image.touch()
            setter = Path(home) / "omarchy"
            setter.write_text('#!/bin/sh\n[ "$1 $2 $3" = "theme bg set" ] || exit 1\n'
                              '/usr/bin/ln -s "$4" "$HOME/.local/state/omarchy/current/background"\n')
            setter.chmod(0o700)
            player.set_background(player.static_background(""))
            self.assertEqual(player.current(), str(image))


class Profiles(unittest.TestCase):
    def test_isolated_paths_and_session_detection(self):
        from core import desktop, paths
        with patch.dict(os.environ, {"PATH": "", "HOME": "/tmp", "LWM_DESKTOP": "offline"}, clear=True):
            self.assertEqual(desktop.detect(), "offline")
            self.assertNotIn("omarchy", str(paths.state_dir()))
            self.assertNotIn("omarchy", str(paths.config_file()))
            os.environ.update(WAYLAND_DISPLAY="test", HYPRLAND_INSTANCE_SIGNATURE="test")
            self.assertEqual(desktop.detect(), "hyprland")
