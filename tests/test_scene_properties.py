import unittest
from unittest.mock import patch

from core.wallpaper import scene_properties as props
from test_playback_regressions import PlaybackCase


class ScenePropertyTests(PlaybackCase):
    def test_author_properties_persist_and_apply_per_scene(self):
        self.add_scene("333")
        self.add_scene("444")
        rows = props.parse_listing("clock - boolean\n\tText: Clock\n\tValue: 0\n\n"
                                   "size - slider\n\tMin: 1\n\tMax: 40\n\tValue: 10\n")
        with patch.object(props, "inspect", return_value={"rows": rows}):
            props.update(self.player, "333", {"clock": "1", "size": "12"})
            with self.assertRaises(ValueError):
                props.update(self.player, "333", {"size": "400"})
        self.assertEqual(self.player.run("apply", "333"), 0)
        self.assertEqual(self.playback()["scene"]["properties"], {"clock": "1", "size": "12.0"})
        self.assertEqual(self.player.run("apply", "444"), 0)
        self.assertNotIn("properties", self.playback()["scene"])
        props.update(self.player, "333", {})
        self.assertEqual(self.player.run("apply", "333"), 0)
        self.assertNotIn("properties", self.playback()["scene"])

    def test_combo_and_color(self):
        row, = props.parse_listing("format - combo\n\tValue: 0\nValues:\n\t\t0 = One\n\t\t1 = Two\n")
        self.assertEqual(props.normalize(row, "1"), "1")
        self.assertEqual(props.normalize({"kind": "color"}, "0.2, 0.3, 1"), "0.2 0.3 1.0")
        with self.assertRaises(ValueError):
            props.normalize(row, "3")
