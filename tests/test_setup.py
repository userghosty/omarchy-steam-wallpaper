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

    def setup_command(self, *args, success=True, action="setup"):
        env = dict(os.environ, HOME=str(self.root), XDG_CONFIG_HOME=str(self.root),
                   XDG_STATE_HOME=str(self.root), XDG_DATA_HOME=str(self.root))
        result = subprocess.run([sys.executable, str(Path(__file__).resolve().parents[1] / "plugin.py"),
                                 action, *args], env=env, text=True, capture_output=True, timeout=8)
        if not success:
            self.assertNotEqual(result.returncode, 0)
            return
        self.assertEqual(result.returncode, 0, result.stderr)
        return json.loads(result.stdout)

    def test_launcher_defaults_to_local_until_a_tab_is_selected(self):
        from unittest.mock import patch
        with patch.dict(os.environ, LWM_PYTHON=sys.executable):
            self.assertEqual(self.setup_command()["tab"], "downloaded")
            self.setup_command("finish", "personal")
            self.assertEqual(self.setup_command()["tab"], "personal")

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

    def test_first_run_after_background_reads_and_upgrade_state(self):
        for action in ("download-queue", "playlist", "schedule", "theme-bindings",
                       "render-settings", "scene-options", "collections"):
            self.setup_command(action=action)
        self.assertTrue(self.setup_command()["firstRun"])

        # Version 1.8 used these same state filenames before the setup wizard.
        self.state.mkdir(parents=True, exist_ok=True)
        fixtures = {"favorites.json": ["123"], "collections.json": {"Night": ["123"]},
                    "render-settings.json": {"fps": 15, "quality": "half"},
                    "scene-options.json": {"fullscreen": "pause"}}
        for name, data in fixtures.items():
            (self.state / name).write_text(json.dumps(data))
        self.assertFalse(self.setup_command()["firstRun"])
        self.assertEqual(self.setup_command(action="favorites"), ["123"])
        self.assertEqual(self.setup_command(action="collections"), [{"name": "Night", "ids": ["123"]}])
        render = self.setup_command(action="render-settings")
        self.assertEqual((render["fps"], render["quality"]), (15, "half"))
        for name, data in fixtures.items():
            self.assertEqual(json.loads((self.state / name).read_text()), data)
