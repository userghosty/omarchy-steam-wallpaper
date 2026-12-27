import tempfile
import unittest
from pathlib import Path
from unittest.mock import ANY, Mock, patch

from core.wallpaper import theme_bindings as bindings


class ThemeBindingTests(unittest.TestCase):
    def test_restore_once_after_theme_activation(self):
        with tempfile.TemporaryDirectory() as directory:
            state = Path(directory)
            player = Mock(state=state)
            player.active.return_value = ""
            player.item.return_value = {"kind": "scene"}
            player.apply.return_value = 0
            with patch.object(bindings, "current_theme", return_value=("night", "one")):
                bindings.update(state, ["bind", "night", "123"])
                self.assertFalse(bindings.status(state)["pending"])
            with patch.object(bindings, "current_theme", return_value=("night", "two")), \
                 patch.object(bindings, "theme_settled", return_value=False):
                self.assertTrue(bindings.status(state)["pending"])
                bindings.tick(player)
                player.apply.assert_not_called()
            with patch.object(bindings, "current_theme", return_value=("night", "two")), \
                 patch.object(bindings, "theme_settled", return_value=True), \
                 patch.object(bindings, "fullscreen_visible", return_value=False):
                bindings.tick(player)
                bindings.tick(player)
                player.apply.assert_called_once_with("123", guard=ANY)
                self.assertFalse(bindings.status(state)["pending"])
                bindings.update(state, ["unbind", "night"])
                self.assertEqual(bindings.status(state)["bindings"], {})
