import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path


PLUGIN = Path(__file__).resolve().parents[1] / "plugin.py"


class PluginCommandTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.config = self.root / "config/omarchy/steam-wallpaper.json"
        self.config.parent.mkdir(parents=True)
        self.library = self.root / "library"
        self.item = self.library / "steamapps/workshop/content/431960/123"
        self.item.mkdir(parents=True)
        (self.item / "project.json").write_text('{"type":"scene","title":"Example"}')
        (self.item / "scene.pkg").write_bytes(b"data")
        self.steamcmd = self.root / "steamcmd"
        self.steamcmd.write_text('''#!/bin/sh
case "$*" in
  *licenses_for_app*) echo 'License packageID 123:' ;;
  *workshop_download_item*) echo 'Success. Downloaded item 123 to example' ;;
esac
''')
        self.steamcmd.chmod(0o755)
        self.config.write_text(json.dumps({"steamcmd": str(self.steamcmd), "steam_roots": [str(self.library)]}))
        notifier = self.root / "omarchy-notification-send"
        notifier.write_text("#!/bin/sh\nexit 0\n")
        notifier.chmod(0o755)
        self.env = {**os.environ, "HOME": str(self.root), "XDG_CONFIG_HOME": str(self.root / "config"),
                    "XDG_STATE_HOME": str(self.root / "state"), "XDG_DATA_HOME": str(self.root / "data"),
                    "PATH": str(self.root) + os.pathsep + os.environ.get("PATH", "")}

    def run_plugin(self, *args, input_text=None):
        return subprocess.run([sys.executable, str(PLUGIN), *args], env=self.env,
                              input=input_text, capture_output=True, text=True, timeout=10)

    def test_v2_profile_round_trip_preserves_other_data(self):
        state = self.root / "state/omarchy/kaba4ok.live-wallpaper"
        state.mkdir(parents=True)
        other = "local-" + "a" * 64
        preset = {"fps": 15, "quality": "half"}
        before = {"configured": False, "fps": 30, "quality": "full",
                  "fullscreen": "pause", "battery": "continue"}
        files = {
            "render-overrides": {"123": preset, other: {"fps": 60, "quality": "quarter"}},
            "render-settings": {"fps": 30, "quality": "full", "beforeProfile": before},
            "favorites": ["123", other],
            "collections": {"Test": ["123", other]},
            "playback": {"history": ["123", other]},
        }
        for name in ("download-queue", "playlist", "monitor-layout", "schedule", "scene-properties",
                     "theme-bindings", "setup", "names", "scene-options", "scroll-speed", "cache-limit"):
            files[name] = {"sentinel": name}
        for name, value in files.items():
            (state / (name + ".json")).write_text(json.dumps(value))
        snapshot = {p: p.read_bytes() for p in self.root.rglob("*") if p.is_file()}
        self.assertEqual(json.loads(self.run_plugin("list").stdout)[0]["renderSettings"], preset)
        self.assertEqual(json.loads(self.run_plugin("favorites").stdout), files["favorites"])
        self.assertEqual(json.loads(self.run_plugin("collections").stdout),
                         [{"name": "Test", "ids": ["123", other]}])
        self.assertEqual(json.loads(self.run_plugin("status", "--json").stdout)["history"],
                         files["playback"]["history"])
        self.assertEqual(json.loads(self.run_plugin("render-settings").stdout)["before"], before)
        self.assertNotEqual(self.run_plugin("wallpaper-settings", "123", "45", "half").returncode, 0)
        self.assertTrue(all(p.read_bytes() == data for p, data in snapshot.items()))
        overrides = state / "render-overrides.json"
        for args in [("60", "quarter"), ("reset",)]:
            self.assertEqual(self.run_plugin("wallpaper-settings", "123", *args).returncode, 0)
            values = json.loads(overrides.read_text())
            self.assertEqual(values[other], files["render-overrides"][other])
            self.assertEqual(values.get("123"), None if args == ("reset",) else values[other])
        self.assertEqual(self.run_plugin("render-settings", "60", "full").returncode, 0)
        global_path = state / "render-settings.json"
        self.assertEqual(json.loads(global_path.read_text())["beforeProfile"], before)
        for path, data in snapshot.items():
            if path not in (overrides, global_path):
                self.assertEqual(path.read_bytes(), data, path)

    def test_v2_invalid_overrides_are_not_overwritten(self):
        path = self.root / "state/omarchy/kaba4ok.live-wallpaper/render-overrides.json"
        path.parent.mkdir(parents=True)
        for invalid in ("[]", "{"):
            path.write_text(invalid)
            self.assertNotEqual(self.run_plugin("wallpaper-settings", "123", "reset").returncode, 0)
            self.assertEqual(path.read_text(), invalid)
    def test_rename_and_reset_preserve_workshop_metadata(self):
        original = (self.item / "project.json").read_bytes()
        self.assertEqual(self.run_plugin("rename", "123", "  Ночная сцена  ").returncode, 0)
        row, = json.loads(self.run_plugin("list").stdout)
        self.assertEqual((row["title"], row["originalTitle"]), ("Ночная сцена", "Example"))
        self.assertEqual(self.run_plugin("rename", "123", "").returncode, 0)
        self.assertEqual(json.loads(self.run_plugin("list").stdout)[0]["title"], "Example")
        self.assertEqual((self.item / "project.json").read_bytes(), original)

    def test_status_json_includes_history_and_preserves_plain_status(self):
        self.assertEqual(self.run_plugin("status").stdout, "")
        result = self.run_plugin("status", "--json")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(json.loads(result.stdout), {"active": "", "history": []})

    @unittest.skipUnless(shutil.which("ffmpeg"), "FFmpeg required")
    def test_personal_video_without_steam(self):
        self.config.write_text("{}")
        source = self.root / "my video.mp4"
        subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "color=blue:s=128x96:d=1",
                        str(source)], check=True)
        result = self.run_plugin("import-video", source.as_uri())
        self.assertEqual(result.returncode, 0, result.stderr)
        key = result.stdout.strip()
        row, = json.loads(self.run_plugin("list").stdout)
        self.assertEqual(row["workshopId"], key)
        self.assertEqual(self.run_plugin("rename", key, "Мои обои").returncode, 0)
        self.assertEqual(json.loads(self.run_plugin("list").stdout)[0]["title"], "Мои обои")
        preview = Path(row["file"])
        self.assertTrue(preview.is_file())
        self.assertNotEqual(preview, source)
        source.write_bytes(b"replaced")
        self.assertEqual(json.loads(self.run_plugin("list").stdout)[0]["file"], str(preview))
        preview.unlink()
        self.assertEqual(json.loads(self.run_plugin("list").stdout)[0]["file"], "")
        self.assertEqual(json.loads(self.run_plugin("favorites", "add", key).stdout), [key])
        self.assertEqual(self.run_plugin("collections", "create", "Videos", key).returncode, 0)
        self.assertEqual(self.run_plugin("remove-video", key).returncode, 0)
        self.assertEqual(json.loads(self.run_plugin("collections").stdout)[0]["ids"], [])
        self.assertEqual(json.loads(self.run_plugin("list").stdout), [])
        self.assertTrue(source.is_file())

    @unittest.skipUnless(shutil.which("ffmpeg"), "FFmpeg required")
    def test_scene_storage_cleanup_after_removal(self):
        from core.wallpaper.local import import_generated

        state = self.root / "state/omarchy/kaba4ok.live-wallpaper"
        folder = state / "optimized"
        folder.mkdir(parents=True)
        source = folder / "output.mp4"
        dest = folder / "Recorded-123.mp4"
        subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "color=red:s=128x96:d=1",
                        str(source)], check=True)
        size = source.stat().st_size
        key = import_generated(state, source, dest)

        def storage(*args):
            result = self.run_plugin("scene-storage", *args)
            self.assertEqual(result.returncode, 0, result.stderr)
            return json.loads(result.stdout)

        self.assertEqual(storage()["available"], 0)
        self.assertEqual(self.run_plugin("remove-video", key).returncode, 0)
        info = storage()
        self.assertEqual(info["available"], size)
        self.assertNotEqual(self.run_plugin("scene-storage", "clean").returncode, 0)
        self.assertTrue(dest.exists())
        self.assertEqual(storage("clean", info["token"])["freedBytes"], size)
        self.assertFalse(dest.exists())
        self.assertEqual(storage()["files"], 0)

    def test_named_collections_persist_independently(self):
        def groups(*args):
            result = self.run_plugin("collections", *args)
            self.assertEqual(result.returncode, 0, result.stderr)
            return json.loads(result.stdout)

        self.assertEqual(groups(), [])
        groups("create", "Ночной город", "123")
        groups("create", "Work")
        groups("add", "Work", "123")
        groups("add", "Work", "123")
        self.assertEqual(groups(), [{"name": "Ночной город", "ids": ["123"]},
                                    {"name": "Work", "ids": ["123"]}])
        for args in (("create", "work"), ("create", " "), ("create", "x" * 49),
                     ("add", "Work", "../123"), ("delete", "missing")):
            self.assertNotEqual(self.run_plugin("collections", *args).returncode, 0)
        groups("remove", "Work", "123")
        self.assertEqual(groups("delete", "Work"), [{"name": "Ночной город", "ids": ["123"]}])
        self.assertEqual(groups("delete", "Ночной город"), [])
        self.assertTrue((self.item / "scene.pkg").exists())

    def test_invalid_collection_data_is_not_overwritten(self):
        path = self.root / "state/omarchy/kaba4ok.live-wallpaper/collections.json"
        path.parent.mkdir(parents=True)
        for data in ('{"broken":', '{"Work": ["invalid"]}', '[]'):
            path.write_text(data)
            self.assertNotEqual(self.run_plugin("collections", "create", "New").returncode, 0)
            self.assertEqual(path.read_text(), data)

    def test_concurrent_collection_updates_are_preserved(self):
        self.assertEqual(self.run_plugin("collections", "create", "Work").returncode, 0)
        keys = {str(i) for i in range(10)}
        processes = [subprocess.Popen([sys.executable, str(PLUGIN), "collections", "add", "Work", key],
                                      env=self.env, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
                     for key in keys]
        for process in processes:
            _, error = process.communicate(timeout=10)
            self.assertEqual(process.returncode, 0, error)
        self.assertEqual(set(json.loads(self.run_plugin("collections").stdout)[0]["ids"]), keys)

    def test_interface_scale(self):
        self.assertEqual(self.run_plugin("ui-scale").stdout.strip(), "100")
        for scale in ("80", "90", "110", "125", "100"):
            self.assertEqual(self.run_plugin("ui-scale", scale).returncode, 0)
            self.assertEqual(self.run_plugin("ui-scale").stdout.strip(), scale)
        for invalid in ("0", "-1", "999", "NaN"):
            self.assertNotEqual(self.run_plugin("ui-scale", invalid).returncode, 0)
        self.assertEqual(self.run_plugin("ui-scale").stdout.strip(), "100")

    def test_language_preference_survives_restart_and_rejects_unknown_values(self):
        self.assertEqual(self.run_plugin("language").stdout.strip(), "system")
        for code in ("ru", "en", "system"):
            self.assertEqual(self.run_plugin("language", code).returncode, 0)
            self.assertNotEqual(self.run_plugin("language", "invalid").returncode, 0)
            self.assertEqual(self.run_plugin("language").stdout.strip(), code)

    def test_balanced_explicitly_configures_default_video_limits(self):
        self.assertFalse(json.loads(self.run_plugin("render-settings").stdout)["configured"])
        self.assertEqual(self.run_plugin("render-settings", "30", "full").returncode, 0)
        self.assertEqual(json.loads(self.run_plugin("render-settings").stdout),
                         {"configured": True, "fps": 30, "quality": "full"})

    def test_profile_snapshot_and_passthrough_reset(self):
        before = {"fps": "30", "quality": "full", "configured": False,
                  "fullscreen": "continue", "battery": "continue"}
        data = {"fps": "15", "quality": "half", "configured": True, "before": before,
                "options": {"fullscreen": "pause", "battery": "pause"}}
        self.assertEqual(self.run_plugin("save-playback", json.dumps(data)).returncode, 0)
        self.assertEqual(json.loads(self.run_plugin("render-settings").stdout)["before"], before)
        self.assertEqual(json.loads(self.run_plugin("scene-options").stdout)["battery"], "pause")
        data.update(fps="30", quality="full", configured=False, before=None,
                    options={"fullscreen": "continue", "battery": "continue"})
        self.assertEqual(self.run_plugin("save-playback", json.dumps(data)).returncode, 0)
        self.assertFalse(json.loads(self.run_plugin("render-settings").stdout)["configured"])
        self.assertEqual(json.loads(self.run_plugin("scene-options").stdout)["fullscreen"], "continue")

    def test_preview_mode_is_independent_of_video_conversion(self):
        self.assertEqual(self.run_plugin("preview-mode").stdout.strip(), "always")
        for mode in ("hover", "off", "always"):
            self.assertEqual(self.run_plugin("preview-mode", mode).returncode, 0)
            self.assertEqual(self.run_plugin("preview-mode").stdout.strip(), mode)
        self.assertNotEqual(self.run_plugin("preview-mode", "unknown").returncode, 0)
        self.assertFalse((self.root / "state/omarchy/kaba4ok.live-wallpaper/render-settings.json").exists())

    def test_cycle_empty_favorites(self):
        for action in ("next-favorite", "previous-favorite"):
            self.assertEqual(self.run_plugin(action).returncode, 13)

    def test_random_favorite_without_downloads(self):
        self.assertEqual(self.run_plugin("random-favorite").returncode, 13)
        self.assertEqual(self.run_plugin("favorites", "add", "999").returncode, 0)
        self.assertEqual(self.run_plugin("random-favorite").returncode, 13)

    def test_library_and_invalid_configuration(self):
        result = self.run_plugin("list")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(json.loads(result.stdout)[0]["workshopId"], "123")
        self.config.write_text("{broken")
        self.assertEqual(self.run_plugin("list").returncode, 9)

    def test_invalid_configuration_reported_consistently(self):
        invalid = ["{broken", "[]", '{"renderer":42}', '{"steam_roots":"/tmp"}',
                   '{"steam_roots":[42]}', '{"steamcmd":false}']
        for value in invalid:
            self.config.write_text(value)
            for args in (("list",), ("status",), ("apply", "123"), ("toggle",), ("download", "123"), ("steam-signin",)):
                with self.subTest(value=value, action=args[0]):
                    result = self.run_plugin(*args, input_text="")
                    self.assertEqual(result.returncode, 9, result.stderr)

    def test_missing_configuration_is_allowed(self):
        self.config.unlink()
        self.assertEqual(self.run_plugin("list").returncode, 0)
        self.assertEqual(self.run_plugin("toggle").returncode, 7)

    def test_restored_queue_skips_installed_and_preserves_signin_pause(self):
        for key in ("123", "456", "456"):
            self.assertEqual(self.run_plugin("download-queue", "enqueue", key, key).returncode, 0)
        self.assertEqual(self.run_plugin("download-queued", "123").returncode, 0)
        self.assertEqual(self.run_plugin("download-queued", "456").returncode, 3)
        data = json.loads(self.run_plugin("download-queue").stdout)
        self.assertEqual(data, {"jobs": [{"itemId": "456", "title": "456"}], "paused": True, "error": 3})
        self.assertEqual(self.run_plugin("download-queued", "456").returncode, 8)
        self.assertFalse(json.loads(self.run_plugin("download-queue", "retry", "456").stdout)["paused"])

    def test_interrupted_queue_parent_recovers_after_steam_child_finishes(self):
        state = self.root / "state/omarchy/kaba4ok.live-wallpaper"
        state.mkdir(parents=True)
        (state / "steam-user").write_text("testuser")
        # A local fake SteamCMD, with no network or credentials.
        self.steamcmd.write_text(f'''#!{sys.executable}
import sys, time
from pathlib import Path
root = Path({str(self.root)!r})
if "+licenses_for_app" in sys.argv:
    print("License packageID 123:")
elif "+workshop_download_item" in sys.argv:
    (root / "started").touch()
    deadline = time.monotonic() + 8
    while not (root / "release").exists() and time.monotonic() < deadline:
        time.sleep(0.02)
    folder = root / "library/steamapps/workshop/content/431960/456"
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "project.json").write_text('{{"type":"scene"}}')
    (folder / "scene.pkg").write_bytes(b"complete")
    print("Success. Downloaded item 456 to example")
''')
        curl = self.root / "curl"
        curl.write_text("#!/bin/sh\nexit 1\n")
        curl.chmod(0o755)
        self.assertEqual(self.run_plugin("download-queue", "enqueue", "456", "Example").returncode, 0)
        proc = subprocess.Popen([sys.executable, str(PLUGIN), "download-queued", "456"],
                                env=self.env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        try:
            deadline = time.monotonic() + 5
            while not (self.root / "started").exists() and time.monotonic() < deadline:
                time.sleep(0.02)
            self.assertTrue((self.root / "started").exists())
            proc.kill()
            proc.wait(timeout=5)
            self.assertEqual(self.run_plugin("download-queued", "456").returncode, 8)
            self.assertEqual(json.loads(self.run_plugin("download-queue").stdout)["jobs"][0]["itemId"], "456")
            (self.root / "release").touch()
            deadline = time.monotonic() + 5
            while time.monotonic() < deadline:
                result = self.run_plugin("download-queued", "456")
                if result.returncode != 8:
                    break
                time.sleep(0.05)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(json.loads(self.run_plugin("download-queue").stdout)["jobs"], [])
        finally:
            (self.root / "release").touch()
            if proc.poll() is None:
                proc.kill()
                proc.wait(timeout=5)

    def test_login_session_and_download(self):
        self.assertEqual(self.run_plugin("steam-session").stdout, "")
        result = self.run_plugin("steam-signin", input_text="testuser\n\n")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertTrue(self.run_plugin("steam-session").stdout.strip().isdigit())
        result = self.run_plugin("download", "123")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("license-verified", result.stdout)

    def test_favorites_persist_and_remove_without_duplicates(self):
        self.assertEqual(json.loads(self.run_plugin("favorites").stdout), [])
        for _ in range(2):
            self.assertEqual(self.run_plugin("favorites", "add", "123").returncode, 0)
        self.assertEqual(json.loads(self.run_plugin("favorites").stdout), ["123"])
        self.assertEqual(self.run_plugin("favorites", "add", "../bad").returncode, 1)
        self.assertEqual(json.loads(self.run_plugin("favorites").stdout), ["123"])
        self.assertEqual(self.run_plugin("favorites", "remove", "123").returncode, 0)
        self.assertEqual(json.loads(self.run_plugin("favorites").stdout), [])

    def test_concurrent_favorite_updates_are_preserved(self):
        commands = [[sys.executable, str(PLUGIN), "favorites", "add", str(i)] for i in range(20)]
        processes = [subprocess.Popen(command, env=self.env, stdout=subprocess.DEVNULL,
                                      stderr=subprocess.PIPE) for command in commands]
        for process in processes:
            _, error = process.communicate(timeout=10)
            self.assertEqual(process.returncode, 0, error)
        self.assertEqual(set(json.loads(self.run_plugin("favorites").stdout)), {str(i) for i in range(20)})

    def test_cache_limit_persists_and_protects_active_and_restore(self):
        state = self.root / "state/omarchy/kaba4ok.live-wallpaper"
        cache = state / "video-cache"
        cache.mkdir(parents=True)
        paths = [cache / (digit * 64 + ".mp4") for digit in "abcd"]
        for index, path in enumerate(paths):
            with path.open("wb") as file:
                file.truncate(160 * 1024 * 1024)
            os.utime(path, (index + 1, index + 1))
        (state / "playback.json").write_text(json.dumps({"target": str(paths[0]), "restore": str(paths[1])}))
        self.assertEqual(json.loads(self.run_plugin("video-cache").stdout)["limitMiB"], 0)
        self.assertEqual(self.run_plugin("video-cache", "limit", "512").returncode, 0)
        self.assertEqual([path.exists() for path in paths], [True, True, False, True])
        self.assertNotEqual(self.run_plugin("video-cache", "limit", "-1").returncode, 0)
        self.assertEqual(json.loads(self.run_plugin("video-cache").stdout)["limitMiB"], 512)
        self.assertEqual(self.run_plugin("video-cache", "limit", "0").returncode, 0)
        self.assertTrue(paths[3].exists())

    def test_video_cache_info_and_clean_keep_active_copy(self):
        state = self.root / "state/omarchy/kaba4ok.live-wallpaper"
        cache = state / "video-cache"
        cache.mkdir(parents=True)
        active = cache / "active.mp4"
        active.write_bytes(b"a" * 10)
        other = cache / "other.mp4"
        other.write_bytes(b"b" * 20)
        (state / "playback.json").write_text(json.dumps({"target": str(active)}))
        info = json.loads(self.run_plugin("video-cache").stdout)
        self.assertEqual(info["bytes"], 30)
        self.assertEqual(info["files"], 2)
        self.assertEqual(info["active"], str(active))
        result = self.run_plugin("video-cache", "clean")
        self.assertEqual(result.returncode, 0, result.stderr)
        cleaned = json.loads(result.stdout)
        self.assertEqual(cleaned["freedBytes"], 20)
        self.assertTrue(active.exists())
        self.assertFalse(other.exists())
        self.assertEqual(self.run_plugin("video-cache", "unknown").returncode, 1)

    def test_no_selection_and_unknown_command(self):
        self.assertEqual(self.run_plugin("toggle").returncode, 7)
        self.assertEqual(self.run_plugin("unknown").returncode, 2)


if __name__ == "__main__":
    unittest.main()
