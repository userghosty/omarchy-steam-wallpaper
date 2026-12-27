"""Load a copy without any Omarchy QML imports or live user state."""

import os
import shutil
import subprocess
import tempfile
import time
import unittest
from pathlib import Path


@unittest.skipUnless(shutil.which("qs") and os.getenv("XDG_RUNTIME_DIR"), "Quickshell runtime required")
class StandaloneWindow(unittest.TestCase):
    def test_open_reactivate_quit(self):
        project = Path(__file__).resolve().parents[1]
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            for name in ("Commons", "Ui", "core", "ui", "i18n"):
                shutil.copytree(project / name, root / name)
            for name in ("linux-live-wallpaper", "plugin.py", "Controller.qml", "shell.qml"):
                shutil.copy(project / name, root / name)
            env = dict(os.environ, HOME=temp, XDG_STATE_HOME=str(root / "state"), XDG_CONFIG_HOME=temp,
                       XDG_DATA_HOME=temp, LWM_DESKTOP="offline", QT_QPA_PLATFORM="offscreen")
            env.pop("HYPRLAND_INSTANCE_SIGNATURE", None)
            env.pop("WAYLAND_DISPLAY", None)
            launcher = str(root / "linux-live-wallpaper")
            with subprocess.Popen([launcher], env=env, stdout=subprocess.PIPE,
                                  stderr=subprocess.STDOUT, text=True) as process:
                try:
                    deadline = time.monotonic() + 8
                    while time.monotonic() < deadline and process.poll() is None:
                        if (root / "state/linux-live-wallpaper/favorites.lock").exists():
                            break
                        time.sleep(0.1)
                    if process.poll() is not None:
                        self.fail(process.communicate()[0])
                    self.assertTrue((root / "state/linux-live-wallpaper/favorites.lock").exists())
                    subprocess.run([launcher], env=env, check=True, timeout=6)
                    self.assertIsNone(process.poll())
                    subprocess.run([launcher, "--quit"], env=env, check=True, timeout=6)
                    output, _ = process.communicate(timeout=6)
                    self.assertEqual(process.returncode, 0, output)
                    for error in ("ReferenceError", "TypeError", "Binding loop", "Failed to load configuration"):
                        self.assertNotIn(error, output)
                finally:
                    if process.poll() is None:
                        process.kill()
