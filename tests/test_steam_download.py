import contextlib
import fcntl
import io
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import steam_download


class SteamDownloadTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.state = self.root / "state/omarchy/kaba4ok.live-wallpaper"
        self.state.mkdir(parents=True)
        (self.state / "steam-user").write_text("testuser\n")
        self.library = self.root / "library"
        self.item = self.library / "steamapps/workshop/content/431960/123"
        self.item.mkdir(parents=True)
        (self.item / "project.json").write_text('{"type":"scene","title":"test"}')
        (self.item / "scene.pkg").write_bytes(b"data")
        self.steamcmd = self.root / "steamcmd"
        self.steamcmd.write_text('''#!/bin/sh
case "$*" in
  *licenses_for_app*)
    case "$TEST_RESULT" in
      no_license) echo 'No active license found for appID 431960.' ;;
      login_error) exit 1 ;;
      *) echo 'License packageID 123:' ;;
    esac ;;
  *workshop_download_item*)
    [ "$TEST_RESULT" = download_error ] && exit 1
    echo 'Success. Downloaded item 123 to example' ;;
esac
''')
        self.steamcmd.chmod(0o755)
        self.config = self.root / "settings.json"
        self.config.write_text(json.dumps({"steamcmd": str(self.steamcmd), "steam_roots": [str(self.library)]}))
        env = {"HOME": str(self.root), "XDG_STATE_HOME": str(self.root / "state"),
               "XDG_DATA_HOME": str(self.root / "data")}
        self.env = patch.dict(os.environ, env)
        self.env.start()
        self.addCleanup(self.env.stop)

    def run_download(self, result):
        with patch.dict(os.environ, {"TEST_RESULT": result}), contextlib.redirect_stdout(io.StringIO()):
            return steam_download.download(str(self.config), "123")

    def test_license_errors(self):
        self.assertEqual(self.run_download("no_license"), 4)
        self.assertEqual(self.run_download("login_error"), 3)

    def test_retry_after_failure(self):
        self.assertEqual(self.run_download("download_error"), 1)
        self.assertEqual(self.run_download("success"), 0)

    def test_busy_lock(self):
        with (self.state / "download.lock").open("w") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            self.assertEqual(self.run_download("success"), 8)

    def test_unsupported_wallpaper(self):
        (self.item / "project.json").write_text('{"type":"web","title":"test"}')
        self.assertEqual(self.run_download("success"), 2)


if __name__ == "__main__":
    unittest.main()
