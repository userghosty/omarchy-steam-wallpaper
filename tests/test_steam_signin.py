import json
import os
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from core.steam import auth as steam_signin


class SteamSigninTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.config = self.root / "settings.json"
        self.config.write_text(json.dumps({"steamcmd": "/bin/true"}))
        self.state = self.root / "state/omarchy/kaba4ok.live-wallpaper"
        env = patch.dict(os.environ, {"HOME": str(self.root), "XDG_STATE_HOME": str(self.root / "state")})
        env.start()
        self.addCleanup(env.stop)

    def test_success_inherits_terminal_and_saves_name(self):
        with patch("builtins.input", side_effect=["testuser", ""]), \
             patch("core.steam.auth.subprocess.run", return_value=SimpleNamespace(returncode=0)) as run, \
             patch("core.steam.auth.verify_license", return_value=0):
            self.assertEqual(steam_signin.signin(str(self.config)), 0)
        self.assertNotIn("stdin", run.call_args_list[0].kwargs)
        self.assertEqual((self.state / "steam-user").read_text(), "testuser\n")
        self.assertEqual((self.state / "steam-user").stat().st_mode & 0o077, 0)

    def test_failed_license_does_not_replace_saved_user(self):
        self.state.mkdir(parents=True)
        userfile = self.state / "steam-user"
        userfile.write_text("previoususer\n")
        with patch("builtins.input", side_effect=["newuser", ""]), \
             patch("core.steam.auth.subprocess.run", return_value=SimpleNamespace(returncode=0)), \
             patch("core.steam.auth.verify_license", return_value=4):
            self.assertEqual(steam_signin.signin(str(self.config)), 4)
        self.assertEqual(userfile.read_text(), "previoususer\n")

    def test_invalid_user_does_not_start_steamcmd(self):
        with patch("builtins.input", return_value="anonymous"), \
             patch("core.steam.auth.subprocess.run") as run:
            self.assertEqual(steam_signin.signin(str(self.config)), 1)
        run.assert_not_called()


if __name__ == "__main__":
    unittest.main()
