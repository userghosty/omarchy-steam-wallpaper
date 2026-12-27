import contextlib
import fcntl
import io
import json
import os
import signal
import sys
import time
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from core.steam import downloads as steam_download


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
        size = patch("core.steam.downloads.workshop_size", return_value=None)
        size.start()
        self.addCleanup(size.stop)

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

    def test_progress_requires_growth_and_rejects_ambiguous_size(self):
        folder = self.library / 'steamapps/workshop/downloads/431960/123'
        folder.mkdir(parents=True)
        file = folder / 'part'
        watcher = steam_download.DownloadProgress([self.library / 'steamapps'], '123', 1000)
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            file.write_bytes(b'x' * 100)
            watcher.sample()
            self.assertEqual(out.getvalue(), '')
            file.write_bytes(b'x' * 300)
            watcher.sample()
            self.assertEqual(out.getvalue(), 'progress:30\n')
            file.write_bytes(b'x' * 1000)
            watcher.sample()
            self.assertEqual(out.getvalue(), 'progress:30\nprogress:unknown\n')

    def test_progress_ignores_multiple_locations(self):
        apps = [self.root / 'one', self.root / 'two']
        for app in apps:
            folder = app / 'workshop/downloads/431960/123'
            folder.mkdir(parents=True)
            (folder / 'part').write_bytes(b'x' * 50)
        watcher = steam_download.DownloadProgress(apps, '123', 100)
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            watcher.sample()
            watcher.sample()
        self.assertEqual(out.getvalue(), '')

    def test_terminating_download_reaps_its_subprocess(self):
        script = """
import os, sys
from core.steam.downloads import run_steamcmd
with open(os.devnull, 'wb') as log:
    run_steamcmd([sys.executable, '-c', 'import os,time;open("child","w").write(str(os.getpid()));time.sleep(20)'],
                 sys.argv[1], os.environ, log, 30)
"""
        child = self.root / "child"
        fd = None
        with subprocess.Popen([sys.executable, "-c", script, str(self.root)],
                              cwd=Path(__file__).resolve().parents[1]) as proc:
            try:
                for _ in range(100):
                    if child.exists() and child.read_text():
                        break
                    time.sleep(0.03)
                pid = int(child.read_text())
                fd = os.pidfd_open(pid)
                proc.terminate()
                proc.wait(timeout=5)
                with self.assertRaises(ProcessLookupError):
                    signal.pidfd_send_signal(fd, 0)
            finally:
                if proc.poll() is None:
                    proc.kill()
                if fd is not None:
                    try:
                        signal.pidfd_send_signal(fd, signal.SIGKILL)
                    except ProcessLookupError:
                        pass
                    finally:
                        os.close(fd)

    def test_timeout_stops_the_process_group(self):
        with patch("core.steam.downloads.subprocess.Popen") as popen, \
             patch("core.steam.downloads.os.killpg") as killpg:
            process = popen.return_value
            process.pid = 123456
            process.wait.side_effect = [subprocess.TimeoutExpired("fake", 1), -9]
            with tempfile.TemporaryFile() as log:
                result = steam_download.run_steamcmd(["fake"], self.state, {}, log, 1)
        self.assertIsNone(result)
        self.assertTrue(popen.call_args.kwargs["start_new_session"])
        killpg.assert_called_once_with(123456, steam_download.signal.SIGKILL)
        self.assertEqual(process.wait.call_count, 2)


if __name__ == "__main__":
    unittest.main()
