"""Compare both CLIs against a disposable profile. Pass a v2.0.0 checkout."""

import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path


def interrupt_profile(env, state):
    journal = state / ".playback-profile.pending"
    crash = """
import os
from core.paths import state_dir
from core.wallpaper import render_settings
save = render_settings.save_state
def interrupt(path, data):
    save(path, data)
    if path.name == "scene-options.json":
        os._exit(77)
render_settings.save_state = interrupt
render_settings.save_playback(state_dir(), dict(options=dict(fullscreen="pause"),
                              configured=True, fps="15", quality="half"))
"""
    result = subprocess.run([sys.executable, "-c", crash], cwd=Path(__file__).resolve().parents[1], env=env, timeout=5)
    if result.returncode != 77 or not journal.is_file():
        raise AssertionError("Profile interruption was not reached")


def check(stable, home):
    launcher = Path(__file__).resolve().parents[1] / "linux-live-wallpaper"
    env = {"HOME": str(home), "PATH": os.defpath, "LANG": "C.UTF-8",
           "PYTHONDONTWRITEBYTECODE": "1", "LWM_DESKTOP": "omarchy"}
    state = home / ".local/state/omarchy/kaba4ok.live-wallpaper"
    theme = state.parent / "current"
    theme.mkdir(parents=True)
    (theme / "theme.name").write_text("Example")
    (theme / "theme.generation").write_text("1")
    config = home / ".config/omarchy/steam-wallpaper.json"
    config.parent.mkdir(parents=True)
    config.write_text(json.dumps({"steam_roots": [str(home / "library")]}))
    item = home / "library/steamapps/workshop/content/431960/123"
    item.mkdir(parents=True)
    (item / "project.json").write_text('{"type":"scene","title":"Test"}')
    (item / "scene.pkg").write_bytes(b"fixture")

    def run(program, *args):
        return subprocess.check_output([sys.executable, program, *args], env=env, timeout=15)

    def snapshot():
        return {p.relative_to(home): p.read_bytes() for p in home.rglob("*")
                if p.is_file() and p.suffix != ".lock" and p.name != "lock"}

    def compare():
        original = snapshot()
        for query in ("setup", "favorites", "collections", "playlist", "schedule", "list",
                      "status --json", "render-settings", "scene-options", "theme-bindings",
                      "scroll-speed", "preview-mode", "language", "download-queue", "video-cache"):
            args = query.split()
            if run(stable, *args) != run(launcher, *args):
                raise AssertionError(query)
        if original != snapshot():
            raise AssertionError("Profile changed while reading")

    for line in ("setup finish downloaded", "favorites add 123", "collections create Demo 123",
                 "playlist Demo ordered 5", "schedule set 08:15 collection Demo", "schedule on",
                 "render-settings 30 full", "wallpaper-settings 123 15 half", "rename 123 Sample",
                 "theme-bindings bind Example 123", "scroll-speed 1 1.5", "preview-mode hover",
                 "language ru", "download-queue enqueue 456 Pending", "video-cache limit 512"):
        run(stable, *line.split())
    run(stable, "scene-options", '{"fullscreen":"game"}')
    (state / "playback.json").write_text('{"history":["123"]}')
    (state / "monitor-layout.json").write_text('{"A":"123"}')
    (state / "scene-properties.json").write_text('{"123":{"speed":"2"}}')
    compare()
    original = snapshot()
    run(launcher, "wallpaper-settings", "123", "60", "quarter")
    run(launcher, "download-queue", "enqueue", "789", "Second")
    compare()
    changed = {path.name for path, data in snapshot().items() if original.get(path) != data}
    if changed != {"render-overrides.json", "download-queue.json"} or original.keys() != snapshot().keys():
        raise AssertionError(changed)
    if json.loads(run(stable, "list"))[0]["renderSettings"] != {"fps": 60, "quality": "quarter"}:
        raise AssertionError("Override not visible to v2")
    if len(json.loads(run(stable, "download-queue"))["jobs"]) != 2:
        raise AssertionError("Queue not visible to v2")
    # Simulate downgrade before the new controller could recover its journal.
    old = {name: json.loads((state / name).read_text())
           for name in ("scene-options.json", "render-settings.json")}
    journal = state / ".playback-profile.pending"
    interrupt_profile(env, state)
    run(stable, "render-settings", "60", "quarter")
    run(launcher, "render-settings")
    if journal.exists() or json.loads(run(stable, "render-settings"))["fps"] != 60:
        raise AssertionError("Recovery overwrote a profile edited by v2 after downgrade")
    if json.loads(run(stable, "scene-options")) != old["scene-options.json"]:
        raise AssertionError("Interrupted scene settings were not restored")
    compare()
    print(f"Two-way v2 check passed across {len(original)} fixture files")


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as folder:
        check(Path(sys.argv[1]).resolve() / "plugin.py", Path(folder))
