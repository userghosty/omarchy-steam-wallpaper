"""Exercise the plugin's QML modules in an isolated offscreen shell."""

import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SHELL = Path("/usr/share/omarchy/shell")


@unittest.skipUnless(shutil.which("qs") and SHELL.is_dir(), "Omarchy Quickshell required")
class ShellTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name).resolve()
        self.state = self.home / "test-state/omarchy/kaba4ok.live-wallpaper"
        for name in ("Commons", "Ui"):
            (self.home / name).symlink_to(SHELL / name)
        for name in ("ui", "i18n"):
            (self.home / name).symlink_to(ROOT / name)

    def shell(self, name):
        shutil.copy(ROOT / "tests/qs" / name, self.home / "shell.qml")
        env = dict(os.environ, HOME=str(self.home), XDG_STATE_HOME=str(self.home / "test-state"),
                   XDG_CONFIG_HOME=str(self.home / "config"), XDG_DATA_HOME=str(self.home / "data"),
                   XDG_CACHE_HOME=str(self.home / "cache"), QT_QPA_PLATFORM="offscreen",
                   QT_QUICK_BACKEND="software", TEST_PLUGIN=str(ROOT / "plugin.py"))
        result = subprocess.run(["qs", "--no-color", "-p", str(self.home)], env=env,
                                stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, timeout=20)
        self.assertEqual(result.returncode, 0, result.stdout)
        self.assertNotRegex(result.stdout, r"(ReferenceError|TypeError|Binding loop)")
        return result.stdout

    def test_storage(self):
        cache = self.state / "video-cache/test.mp4"
        export = self.state / "optimized/unknown.mp4"
        for path, size in [(cache, 1024), (export, 42)]:
            path.parent.mkdir(parents=True)
            path.write_bytes(bytes(size))
        log = self.shell("storage.qml")
        for expected in ("initial 1.0 KiB 1 42 B", "limit 512 false",
                         "clean cacheCleared 1.0 KiB 0", "empty cacheAlreadyEmpty false"):
            self.assertIn(expected, log, log)
        self.assertFalse(cache.exists())
        self.assertEqual(export.stat().st_size, 42)

    def test_preview_and_rename(self):
        shutil.copy(ROOT / "preview.png", self.home / "preview.png")
        log = self.shell("windows.qml")
        for expected in ("preview true", "closed false false", "saved false", "failed true 2"):
            self.assertIn(expected, log, log)
        self.assertEqual((self.state / "names.json").read_text().strip(), "{}")
