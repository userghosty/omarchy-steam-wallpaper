import concurrent.futures
import fcntl
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from core.errors import ExitCode
from core.steam import downloads, queue


class DownloadQueueTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.state = Path(folder.name)
        self.path = self.state / "download-queue.json"
        for target, value in (("state_dir", self.state), ("load_settings", {}), ("library.steam_apps", [self.state])):
            mock = patch("core.steam.downloads." + target, return_value=value)
            mock.start()
            self.addCleanup(mock.stop)

    def add(self, key):
        return queue.update(self.state, ["enqueue", key, "Title " + key])

    def keys(self):
        return [row["itemId"] for row in queue.update(self.state, [])["jobs"]]

    def download(self, key):
        return downloads.download("unused", key, queued=True)

    def test_empty_corrupt_and_untrusted_rows(self):
        self.assertEqual(self.keys(), [])
        for raw in (b"{", b"null", b"\xff", b'{"jobs":3}'):
            self.path.write_bytes(raw)
            self.assertEqual(self.keys(), [])
        self.path.write_text(json.dumps({"jobs": [None, {"itemId": "abc"},
            {"itemId": "12", "password": "secret"}, {"itemId": "12"}], "token": "secret"}))
        self.add("34")
        self.assertEqual(self.keys(), ["12", "34"])
        self.assertNotIn("secret", self.path.read_text())
        self.assertEqual(self.path.stat().st_mode & 0o077, 0)

    def test_serial_mutations_and_pause(self):
        for key in ("1", "2", "3", "2"):
            self.add(key)
        self.assertEqual(self.keys(), ["1", "2", "3"])
        queue.update(self.state, ["remove", "1"])
        queue.update(self.state, ["remove", "2"])
        self.assertEqual(self.keys(), ["1", "3"])
        queue.finish(self.state, "1", ExitCode.SIGN_IN_REQUIRED)
        self.assertEqual(queue.update(self.state, [])["error"], 3)
        self.assertFalse(queue.ready(self.state, "1"))
        queue.update(self.state, ["retry", "1"])
        self.assertTrue(queue.ready(self.state, "1"))
        queue.finish(self.state, "1", ExitCode.FAILURE)
        queue.update(self.state, ["remove", "1"])
        self.assertTrue(queue.ready(self.state, "3"))
        self.add("4")
        queue.update(self.state, ["clear", "3"])
        self.assertEqual(self.keys(), ["3"])
        queue.finish(self.state, "3", ExitCode.UNSUPPORTED)
        self.assertEqual(self.keys(), [])

    def test_concurrent_updates_keep_each_job_once(self):
        with concurrent.futures.ThreadPoolExecutor(6) as pool:
            list(pool.map(self.add, map(str, list(range(10)) * 2)))
        self.assertCountEqual(self.keys(), map(str, range(10)))

    def test_existing_download_skipped_and_empty_package_retried(self):
        self.add("123")
        folder = self.state / "workshop/content/431960/123"
        folder.mkdir(parents=True)
        (folder / "project.json").write_text('{"type":"scene"}')
        package = folder / "scene.pkg"
        package.touch()
        with patch.object(downloads, "transfer", return_value=ExitCode.FAILURE) as transfer:
            self.assertEqual(self.download("123"), ExitCode.FAILURE)
            transfer.assert_called_once()
            self.assertTrue(queue.update(self.state, [])["paused"])
            package.write_bytes(b"complete")
            queue.update(self.state, ["retry", "123"])
            self.assertEqual(self.download("123"), ExitCode.SUCCESS)
            transfer.assert_called_once()
        self.assertEqual(self.keys(), [])

    def test_surviving_child_blocks_restart_until_it_exits(self):
        self.add("1")
        self.add("2")
        with (self.state / "download.lock").open("a") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            child = subprocess.Popen([sys.executable, "-c", "input()"], stdin=subprocess.PIPE,
                                     pass_fds=(lock.fileno(),))
        try:
            with patch.object(downloads, "transfer") as transfer:
                self.assertEqual(self.download("1"), ExitCode.BUSY)
                transfer.assert_not_called()
                self.assertTrue(queue.ready(self.state, "1"))
        finally:
            child.communicate(b"done\n", timeout=5)
        with patch.object(downloads, "transfer", return_value=ExitCode.SUCCESS) as transfer:
            self.assertEqual(self.download("2"), ExitCode.BUSY)
            self.assertEqual(self.download("1"), ExitCode.SUCCESS)
            self.assertEqual(self.download("1"), ExitCode.BUSY)
            transfer.assert_called_once()
        self.assertEqual(self.keys(), ["2"])

    def test_closed_progress_pipe_does_not_interrupt_transfer(self):
        self.add("123")
        def transfer(*args):
            downloads.report("license-verified")
            downloads.report("progress:40")
            return ExitCode.SUCCESS
        with patch.object(downloads, "transfer", transfer), patch.object(sys, "stdout") as pipe:
            pipe.write.side_effect = BrokenPipeError()
            self.assertEqual(self.download("123"), ExitCode.SUCCESS)
            sys.stdout.close()
        self.assertEqual(self.keys(), [])

    def test_download_child_inherits_lock(self):
        with (self.state / "download.lock").open("a") as lock, tempfile.TemporaryFile() as log:
            command = [sys.executable, "-c", f"import os; os.fstat({lock.fileno()})"]
            self.assertEqual(downloads.run_steamcmd(command, self.state, os.environ, log, 5,
                                                  lock_fd=lock.fileno()), 0)

    def test_partial_content_with_staging_is_resumed(self):
        self.add("123")
        folder = self.state / "workshop/content/431960/123"
        folder.mkdir(parents=True)
        (folder / "project.json").write_text('{"type":"scene"}')
        (folder / "scene.pkg").write_bytes(b"partial")
        (self.state / "workshop/downloads/431960/123").mkdir(parents=True)
        with patch.object(downloads, "transfer", return_value=ExitCode.SUCCESS) as transfer:
            self.assertEqual(self.download("123"), ExitCode.SUCCESS)
            transfer.assert_called_once()
        self.assertEqual(self.keys(), [])
