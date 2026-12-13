import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from core.steam import library


class LibraryTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.outside = self.root / "outside"
        self.outside.mkdir()
        self.outside_video = self.outside / "outside.mp4"
        self.outside_thumb = self.outside / "outside.png"
        self.outside_video.write_bytes(b"video")
        self.outside_thumb.write_bytes(b"image")

    def app(self, name):
        return self.root / name / "steamapps"

    def content(self, name):
        return self.app(name) / "workshop/content/431960"

    def item(self, library_name, item_id, project=None, files=None):
        directory = self.content(library_name) / item_id
        directory.mkdir(parents=True)
        if project is not None:
            text = project if isinstance(project, str) else json.dumps(project)
            (directory / "project.json").write_text(text)
        for name, data in (files or {}).items():
            (directory / name).write_bytes(data)
        return directory

    def scene(self, library_name, item_id, title=None, preview="preview.png", package=True):
        files = {"preview.png": b"image"} if preview == "preview.png" else {}
        if package:
            files["scene.pkg"] = b"package"
        return self.item(library_name, item_id, {
            "type": "scene",
            "title": title or item_id,
            "preview": preview,
        }, files)

    def video(self, library_name, item_id, title=None, filename="video.mp4"):
        return self.item(library_name, item_id, {
            "type": "video",
            "title": title or item_id,
            "file": filename,
            "preview": "preview.png",
        }, {"video.mp4": b"video", "preview.png": b"image"})

    def found(self, apps=None):
        return {item["workshopId"]: item for item in library.items(apps or [self.app("lib1")])}

    def test_items_from_multiple_libraries_include_every_valid_wallpaper(self):
        self.item("lib1", "100", "{broken", {})
        self.scene("lib2", "200", "Scene")
        self.video("lib2", "201", "Video")

        found = self.found([self.app("lib1"), self.app("lib2")])

        self.assertEqual(set(found), {"200", "201"})
        self.assertEqual(found["200"]["kind"], "scene")
        self.assertEqual(found["201"]["kind"], "video")

    def test_bad_configured_root_does_not_hide_later_library(self):
        bad = self.root / "bad"
        good = self.root / "good"
        (good / "steamapps").mkdir(parents=True)
        original_resolve = Path.resolve

        def failing_resolve(path, *args, **kwargs):
            if path == bad / "steamapps":
                raise OSError("simulated unavailable disk")
            return original_resolve(path, *args, **kwargs)

        with patch("core.steam.library.Path.resolve", new=failing_resolve):
            apps = library.steam_apps({"steam_roots": [str(bad), str(good)]})
        self.assertIn((good / "steamapps").resolve(), apps)

    def test_bad_vdf_path_does_not_hide_later_library(self):
        root = self.root / "steam"
        bad = self.root / "bad-vdf"
        good = self.root / "good-vdf"
        (root / "steamapps").mkdir(parents=True)
        (good / "steamapps").mkdir(parents=True)
        (root / "steamapps/libraryfolders.vdf").write_text(f'"path" "{bad}"\n"path" "{good}"\n')
        original_resolve = Path.resolve

        def failing_resolve(path, *args, **kwargs):
            if path == bad / "steamapps":
                raise OSError("simulated unavailable disk")
            return original_resolve(path, *args, **kwargs)

        with patch("core.steam.library.Path.resolve", new=failing_resolve):
            apps = library.steam_apps({"steam_roots": [str(root)]})
        self.assertIn((good / "steamapps").resolve(), apps)

    def test_unknown_home_path_does_not_hide_later_library(self):
        good = self.root / "good"
        (good / "steamapps").mkdir(parents=True)
        apps = library.steam_apps({"steam_roots": ["~no_such_wallpaper_user/library", str(good)]})
        self.assertIn((good / "steamapps").resolve(), apps)

    def test_corrupt_and_missing_project_json_are_skipped(self):
        self.item("lib1", "100", "{broken", {})
        self.item("lib1", "101", None, {})
        self.scene("lib1", "102")
        self.item("lib2", "103", "[]", {})

        found = self.found([self.app("lib1"), self.app("lib2")])

        self.assertEqual(set(found), {"102"})

    def test_incomplete_downloads_without_scene_package_or_video_are_skipped(self):
        self.scene("lib1", "100", package=False)
        self.item("lib1", "101", {"type": "video", "title": "Missing video", "preview": "preview.png"},
                  {"preview.png": b"image"})
        self.video("lib1", "102")

        found = self.found()

        self.assertEqual(set(found), {"102"})

    def test_broken_and_cyclic_symlinks_do_not_hide_valid_items(self):
        content = self.content("lib1")
        content.mkdir(parents=True)
        (content / "100").symlink_to(content / "missing")
        (content / "101").symlink_to(content / "101")
        broken_project = self.scene("lib1", "102")
        (broken_project / "project.json").unlink()
        (broken_project / "project.json").symlink_to(broken_project / "missing.json")
        cyclic_project = self.scene("lib1", "103")
        (cyclic_project / "project.json").unlink()
        (cyclic_project / "project.json").symlink_to("project.json")
        broken_preview = self.scene("lib1", "104")
        (broken_preview / "preview.png").unlink()
        (broken_preview / "preview.png").symlink_to(broken_preview / "missing.png")
        broken_package = self.scene("lib1", "105")
        (broken_package / "scene.pkg").unlink()
        (broken_package / "scene.pkg").symlink_to(broken_package / "missing.pkg")
        cyclic_package = self.scene("lib1", "106")
        (cyclic_package / "scene.pkg").unlink()
        (cyclic_package / "scene.pkg").symlink_to("scene.pkg")
        cyclic_video = self.video("lib1", "107")
        (cyclic_video / "video.mp4").unlink()
        (cyclic_video / "video.mp4").symlink_to("video.mp4")
        self.scene("lib1", "108")

        found = self.found()

        self.assertEqual(set(found), {"104", "108"})
        self.assertIsNone(found["104"]["thumb"])

    def test_preview_and_video_symlinks_outside_item_are_rejected(self):
        scene = self.scene("lib1", "100")
        (scene / "preview.png").unlink()
        (scene / "preview.png").symlink_to(self.outside_thumb)
        unsafe_video = self.video("lib1", "101")
        (unsafe_video / "video.mp4").unlink()
        (unsafe_video / "video.mp4").symlink_to(self.outside_video)
        unsafe_package = self.scene("lib1", "102")
        (unsafe_package / "scene.pkg").unlink()
        (unsafe_package / "scene.pkg").symlink_to(self.outside / "outside.pkg")
        (self.outside / "outside.pkg").write_bytes(b"package")
        self.video("lib1", "103")

        found = self.found()

        self.assertEqual(set(found), {"100", "103"})
        self.assertIsNone(found["100"]["thumb"])
        for item in found.values():
            for key in ("file", "thumb"):
                if item[key]:
                    self.assertTrue(Path(item[key]).resolve().is_relative_to(Path(item["dir"]).resolve()))

    def test_parent_and_absolute_paths_in_project_json_are_rejected(self):
        self.item("lib1", "100", {
            "type": "video", "title": "Parent video", "file": "../outside.mp4", "preview": "preview.png",
        }, {"preview.png": b"image"})
        self.item("lib1", "101", {
            "type": "video", "title": "Absolute video", "file": str(self.outside_video), "preview": "preview.png",
        }, {"preview.png": b"image"})
        self.item("lib1", "102", {
            "type": "video", "title": "Nested parent video", "file": "sub/../../outside.mp4",
            "preview": "preview.png",
        }, {"preview.png": b"image"})
        self.scene("lib1", "103", preview="../outside.png")
        self.scene("lib1", "104", preview=str(self.outside_thumb))
        safe = self.scene("lib1", "105")

        found = self.found()

        self.assertEqual(set(found), {"103", "104", "105"})
        self.assertIsNone(found["103"]["thumb"])
        self.assertIsNone(found["104"]["thumb"])
        self.assertEqual(found["105"]["thumb"], str((safe / "preview.png").resolve()))

    def test_duplicate_ids_use_first_valid_item_and_broken_copy_does_not_hide_it(self):
        self.item("lib1", "200", None, {})
        self.scene("lib2", "200", "Second library")
        self.scene("lib1", "201", "First library")
        self.scene("lib2", "201", "Other library")

        found = self.found([self.app("lib1"), self.app("lib2")])

        self.assertEqual(set(found), {"200", "201"})
        self.assertEqual(found["200"]["title"], "Second library")
        self.assertEqual(found["201"]["title"], "First library")

    def test_unreadable_project_json_does_not_hide_other_items(self):
        if os.geteuid() == 0:
            self.skipTest("permission denial is not reproducible as root")
        self.scene("lib1", "300")
        unreadable = self.scene("lib1", "301")
        (unreadable / "project.json").chmod(0)
        self.addCleanup((unreadable / "project.json").chmod, 0o600)
        self.scene("lib1", "302")

        found = self.found()

        self.assertEqual(set(found), {"300", "302"})

    def test_unreadable_library_does_not_hide_other_libraries(self):
        bad = self.app("bad")
        (bad / "workshop/content/431960").mkdir(parents=True)
        self.scene("good", "400")
        self.scene("good", "401")
        original_glob = Path.glob

        def failing_glob(path, pattern):
            if path == bad / "workshop/content/431960":
                raise PermissionError("simulated unreadable library")
            return original_glob(path, pattern)

        with patch("core.steam.library.Path.glob", new=failing_glob):
            found = self.found([bad, self.app("good")])

        self.assertEqual(set(found), {"400", "401"})

    def test_io_error_while_inspecting_one_item_does_not_hide_other_items(self):
        broken = self.scene("lib1", "500")
        self.scene("lib1", "501")
        original_resolve = Path.resolve

        def failing_resolve(path, *args, **kwargs):
            if path == broken / "scene.pkg":
                raise OSError("simulated I/O error")
            return original_resolve(path, *args, **kwargs)

        with patch("core.steam.library.Path.resolve", new=failing_resolve):
            found = self.found()

        self.assertEqual(set(found), {"501"})

    def test_invalid_configuration_still_exits_with_code_9(self):
        config = self.root / "settings.json"
        config.write_text("{broken")
        with patch("core.steam.library.sys.argv", ["core.steam.library.py", str(config), "list"]), \
             patch("sys.stderr"):
            with self.assertRaises(SystemExit) as error:
                library.main()
        self.assertEqual(error.exception.code, 9)


if __name__ == "__main__":
    unittest.main()
