import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from core.paths import current_background
from core.wallpaper import exports, local
from core.wallpaper.state import CacheBusy, save_state, state_lock


class ExportTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        home = patch.dict(os.environ, HOME=str(self.root))
        home.start()
        self.addCleanup(home.stop)
        self.folder = self.root / "optimized"
        self.folder.mkdir()
        (self.root / "videos").mkdir()

    def generate(self, name="Recorded-42.mp4"):
        path = self.folder / name
        output = self.folder / "output.mp4"
        output.write_bytes(b"data")
        with patch.object(local, "import_video", return_value=local.reference_id(path)):
            local.import_generated(self.root, output, path)
        output.unlink(missing_ok=True)
        return path

    def test_only_detached_exports_can_be_cleaned(self):
        orphan = self.generate()
        kept = self.generate("Trim-42-0-1000.mp4")
        key = local.reference_id(kept)
        save_state(self.root / "videos" / (key + ".json"), {"file": str(kept)})
        original = self.folder / "Optimized-55.mp4"
        original.write_bytes(b"mine")
        info = exports.storage(self.root)
        self.assertEqual((info["bytes"], info["files"], info["available"]), (12, 3, 4))
        self.assertTrue(orphan.exists())
        result = exports.storage(self.root, info["token"])
        self.assertEqual((result["bytes"], result["freedBytes"]), (8, 4))
        self.assertFalse(orphan.exists())
        self.assertEqual(original.read_bytes(), b"mine")
        self.assertTrue(kept.exists())

    def test_playback_and_background(self):
        target, restore, current, source = [self.generate(f"Optimized-{n}.mp4") for n in range(4)]
        save_state(self.root / "playback.json", {"target": str(target), "restore": str(restore),
                                                "id": local.reference_id(source)})
        background = current_background()
        background.parent.mkdir(parents=True)
        background.symlink_to(current)
        self.assertEqual(exports.storage(self.root)["available"], 0)

    def test_changed_files_and_links_are_protected(self):
        self.generate().write_bytes(b"changed")
        replacement = self.generate("Optimized-7.mp4")
        replacement.unlink()
        replacement.write_bytes(b"mine")
        alias = self.generate("Optimized-8.mp4")
        alias.unlink()
        alias.symlink_to(replacement)
        self.assertEqual(exports.storage(self.root)["available"], 0)

    def test_stale_confirmation_and_busy_lock(self):
        first = self.generate()
        token = exports.storage(self.root)["token"]
        second = self.generate("Optimized-1.mp4")
        with self.assertRaises(ValueError):
            exports.storage(self.root, token)
        with state_lock(self.root), self.assertRaises(CacheBusy):
            exports.storage(self.root)
        self.assertTrue(first.exists() and second.exists())

    def test_broken_state_stops_cleanup(self):
        path = self.generate()
        token = exports.storage(self.root)["token"]
        (self.root / "playback.json").write_text("{")
        with self.assertRaises(ValueError):
            exports.storage(self.root, token)
        self.assertTrue(path.exists())
