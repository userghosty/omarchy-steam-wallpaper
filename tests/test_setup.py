import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


class SetupTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.state = self.root / "omarchy/kaba4ok.live-wallpaper"

    def setup_command(self, *args, success=True):
        env = dict(os.environ, HOME=str(self.root), XDG_CONFIG_HOME=str(self.root),
                   XDG_STATE_HOME=str(self.root), XDG_DATA_HOME=str(self.root))
        result = subprocess.run([sys.executable, str(Path(__file__).resolve().parents[1] / "plugin.py"),
                                 "setup", *args], env=env, text=True, capture_output=True, timeout=8)
        if not success:
            self.assertNotEqual(result.returncode, 0)
            return
        self.assertEqual(result.returncode, 0, result.stderr)
        return json.loads(result.stdout)

    def test_new_install_is_read_only_until_finished(self):
        self.assertTrue(self.setup_command()["firstRun"])
        self.assertFalse(self.state.exists())
        self.state.mkdir(parents=True)
        (self.state / "lock").touch()
        self.assertTrue(self.setup_command()["firstRun"])
        for tab in ("personal", "downloaded", "catalog"):
            expected = {"firstRun": False, "tab": tab}
            self.assertEqual(self.setup_command("finish", tab), expected)
            self.assertEqual(self.setup_command(), expected)

    def test_existing_settings_or_local_videos_skip_wizard(self):
        self.state.mkdir(parents=True)
        for name in ("playback.json", "steam-user", "render-settings.json", "videos/local-123.json"):
            path = self.state / name
            path.parent.mkdir(exist_ok=True)
            path.write_text("unchanged")
            self.assertFalse(self.setup_command()["firstRun"])
            self.assertEqual(path.read_text(), "unchanged")
            path.unlink()
        (self.root / "omarchy/steam-wallpaper.json").write_text("{}")
        self.assertFalse(self.setup_command()["firstRun"])

    def test_invalid_selection_cannot_replace_preferences(self):
        self.setup_command("finish", "personal")
        self.setup_command("finish", "invalid", success=False)
        self.assertEqual(self.setup_command()["tab"], "personal")
