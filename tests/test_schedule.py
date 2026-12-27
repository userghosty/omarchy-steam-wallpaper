import tempfile
import unittest
from datetime import datetime
from pathlib import Path
from unittest.mock import ANY, Mock, patch

from core.wallpaper import schedule


class ScheduleTests(unittest.TestCase):
    def test_midnight_and_once_per_slot(self):
        with tempfile.TemporaryDirectory() as directory:
            state = Path(directory)
            schedule.settings(state, ["set", "08:00", "wallpaper", "1"])
            schedule.settings(state, ["set", "20:00", "wallpaper", "2"])
            schedule.settings(state, ["on"])
            player = Mock(state=state)
            player.active.return_value = "3"
            player.item.return_value = {"kind": "video"}
            player.apply.return_value = 0
            now = datetime(2026, 12, 21, 1)
            with patch.object(schedule, "fullscreen_visible", return_value=True):
                schedule.tick(player, now)
                player.apply.assert_not_called()
            with patch.object(schedule, "fullscreen_visible", return_value=False):
                schedule.tick(player, now)
                schedule.tick(player, now)
                player.apply.assert_called_once_with("2", guard=ANY)
                schedule.tick(player, datetime(2026, 12, 21, 8))
                self.assertEqual(player.apply.call_args.args, ("1",))
                schedule.settings(state, ["off"])
                schedule.tick(player, datetime(2026, 12, 21, 20))
                self.assertEqual(player.apply.call_count, 2)
