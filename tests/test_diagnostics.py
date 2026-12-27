import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


PLUGIN = Path(__file__).resolve().parents[1] / "plugin.py"


class DiagnosticTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.config = self.root / "omarchy/steam-wallpaper.json"
        self.config.parent.mkdir()
        self.env = dict(os.environ, HOME=str(self.root), PATH=str(self.root),
                        XDG_STATE_HOME=str(self.root), XDG_CONFIG_HOME=str(self.root),
                        XDG_DATA_HOME=str(self.root))
        (self.root / "python").symlink_to(sys.executable)

    def tool(self, name, body="exit 0"):
        path = self.root / name
        path.write_text("#!/bin/sh\n" + body + "\n")
        path.chmod(0o755)
        return str(path)

    def check(self, *args):
        return subprocess.run([sys.executable, str(PLUGIN), "dependencies", *args],
                              env=self.env, cwd=self.root, capture_output=True, text=True, timeout=10)

    def report(self):
        result = self.check("--json")
        self.assertEqual(result.returncode, 0, result.stderr)
        return json.loads(result.stdout)

    def test_video_without_steam(self):
        self.tool("ffmpeg")
        self.tool("ffprobe")
        self.assertEqual(self.check().stdout, "curl\ninotifywait\n")
        data = self.report()
        self.assertEqual(data["video"], [])
        self.assertEqual(data["downloads"], ["SteamCMD"])
        self.assertIn("linux-wallpaperengine", data["scenes"])
        self.assertIn("assets", data["scenes"])

    def test_configured_tools_and_recording_support(self):
        assets = self.root / "steamapps/common/wallpaper_engine/assets"
        assets.mkdir(parents=True)
        for tool in ("curl", "inotifywait", "ffmpeg", "ffprobe"):
            self.tool(tool)
        self.config.write_text(json.dumps({
            "steam_roots": [str(self.root)],
            "steamcmd": self.tool("custom-steam", ": > steamed"),
            "renderer": self.tool("custom-renderer", 'test "$1" = --help || exit 1\necho --window --screenshot-sequence --screenshot-count')
        }))
        self.assertFalse(any(self.report().values()))
        self.assertFalse((self.root / "steamed").exists())
        self.tool("custom-renderer", "echo --window")
        data = self.report()
        self.assertEqual(data["scenes"], [])
        self.assertEqual(data["recording"], ["sequence"])

    def test_missing_assets_and_invalid_config(self):
        self.tool("linux-wallpaperengine")
        self.assertEqual(self.report()["scenes"], ["assets"])
        self.config.write_text("{")
        self.assertEqual(self.check("--json").returncode, 9)
        self.assertEqual(self.check().returncode, 0)

    def test_renderer_failure_is_distinct_from_missing_tools(self):
        assets = self.root / "assets"
        assets.mkdir()
        self.config.write_text(json.dumps({"assets": str(assets)}))
        self.tool("linux-wallpaperengine", "exit 1")
        data = self.report()
        self.assertEqual(data["video"], ["ffmpeg", "ffprobe"])
        self.assertEqual(data["recording"], ["ffmpeg", "ffprobe", "probeFailed"])
        self.assertEqual(data["scenes"], [])
