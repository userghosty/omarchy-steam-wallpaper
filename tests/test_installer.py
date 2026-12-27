import hashlib
import io
import json
import os
import subprocess
import sys
import tarfile
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from core import installer
from core.paths import find_tool
from core.steam.library import steam_apps


class InstallerTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        env = patch.dict(os.environ, HOME=str(self.root), PATH=str(self.root),
                         XDG_CONFIG_HOME=str(self.root), XDG_DATA_HOME=str(self.root),
                         XDG_STATE_HOME=str(self.root))
        env.start()
        self.addCleanup(env.stop)
        (self.root / "curl").touch(mode=0o700)
        self.archive = self.root / "fixture.tar.gz"

    def fixture(self, tool, name):
        with tarfile.open(self.archive, "w:gz") as tar:
            entry = tarfile.TarInfo(name)
            entry.mode = 0o755
            entry.size = 4
            tar.addfile(entry, io.BytesIO(b"test"))
        digest = hashlib.sha256(self.archive.read_bytes()).hexdigest()
        return patch.dict(installer.PACKAGES[tool], sha256=digest, size=self.archive.stat().st_size)

    def download(self, package, path):
        path.write_bytes(self.archive.read_bytes())

    def install(self, tool, settings=None):
        with patch.object(installer, "download", self.download):
            return installer.install(tool, settings or {})

    def test_preview_never_installs_or_runs_curl(self):
        script = Path(__file__).resolve().parents[1] / "plugin.py"
        result = subprocess.run([sys.executable, str(script), "install-tool", "renderer"],
                                text=True, capture_output=True, timeout=5)
        self.assertEqual(result.returncode, 0, result.stderr)
        plan = json.loads(result.stdout)
        self.assertTrue(plan["url"].startswith("https://github.com/"))
        self.assertFalse(Path(plan["destination"]).exists())
        self.assertFalse((self.root / ".local").exists())

    def test_both_layouts_and_discovery(self):
        for tool, name in (("steamcmd", "steamcmd.sh"), ("renderer", "bundle/linux-wallpaperengine")):
            with self.fixture(tool, name):
                path = Path(self.install(tool))
                self.assertEqual(path.read_bytes(), b"test")
                self.assertEqual(find_tool({}, tool, "missing"), str(path))
                if tool == "steamcmd":
                    (path.parent / "steamapps").mkdir()
                    self.assertIn(path.parent / "steamapps", steam_apps({}))
                with self.assertRaises(installer.InstallError):
                    self.install(tool)
                self.assertEqual(path.read_bytes(), b"test")

    def test_checksum_failure_cleans_staging(self):
        with self.fixture("renderer", "bundle/linux-wallpaperengine"):
            self.archive.write_bytes(b"modified")
            with self.assertRaisesRegex(installer.InstallError, "installChecksum"):
                self.install("renderer")
        self.assertEqual(list((self.root / ".local/opt").iterdir()), [])

    def test_rejects_escape_and_missing_launcher(self):
        for name in ("../../outside", "other"):
            with self.fixture("renderer", name):
                with self.assertRaisesRegex(installer.InstallError, "installArchive"):
                    self.install("renderer")
        self.assertFalse((self.root / ".local/opt/outside").exists())
        self.assertEqual(list((self.root / ".local/opt").iterdir()), [])

    def test_explicit_config_and_existing_directory_take_priority(self):
        with self.assertRaisesRegex(installer.InstallError, "installConfigured"):
            self.install("renderer", {"renderer": "/not/found"})
        dest = self.root / ".local/opt/steam-workshop-renderer"
        dest.mkdir(parents=True)
        (dest / "keep").write_text("unchanged")
        with self.assertRaisesRegex(installer.InstallError, "installExists"):
            self.install("renderer")
        self.assertEqual((dest / "keep").read_text(), "unchanged")

    def test_cancel_stops_download_and_discards_partial_archive(self):
        import time

        marker = self.root / "curl.pid"
        (self.root / "curl").write_text(
            "#!" + sys.executable + "\nimport os,sys,time\nfrom pathlib import Path\n"
            "Path(sys.argv[sys.argv.index('--output')+1]).write_bytes(b'partial')\n"
            "Path('curl.pid').write_text(str(os.getpid()))\ntime.sleep(12)\n")
        script = Path(__file__).resolve().parents[1] / "plugin.py"
        with subprocess.Popen([sys.executable, str(script), "install-tool", "renderer", "--confirm"],
                              cwd=self.root, stdout=subprocess.PIPE, text=True) as process:
            try:
                deadline = time.monotonic() + 5
                while not marker.exists() and time.monotonic() < deadline and process.poll() is None:
                    time.sleep(.02)
                self.assertTrue(marker.exists())
                process.terminate()
                output, _ = process.communicate(timeout=4)
                self.assertEqual(json.loads(output), {"error": "installCancelled"})
                with self.assertRaises(ProcessLookupError):
                    os.kill(int(marker.read_text()), 0)
                self.assertEqual(list((self.root / ".local/opt").iterdir()), [])
            finally:
                if process.poll() is None:
                    process.kill()
