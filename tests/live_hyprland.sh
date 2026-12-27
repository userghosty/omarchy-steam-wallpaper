#!/usr/bin/env bash
# Explicit opt-in. Start a child compositor and target only its verified socket.
set -euo pipefail
cd "$(dirname "$0")/.."
for tool in Hyprland hyprctl grim qs systemctl systemd-run systemd-notify ffmpeg ffprobe; do
  command -v "$tool" >/dev/null
done
parent_display=${WAYLAND_DISPLAY:?Wayland required}
parent_signature=${HYPRLAND_INSTANCE_SIGNATURE:-}
work=$(mktemp -d)
export HOME="$work" XDG_STATE_HOME="$work/state" XDG_CONFIG_HOME="$work/config"
export XDG_DATA_HOME="$work/data" XDG_CACHE_HOME="$work/cache"
unset LWM_DESKTOP
touch "$work/test.lua"
HYPRLAND_NO_SD_VARS=1 HYPRLAND_NO_RT=1 Hyprland -c "$work/test.lua" >"$work/log" 2>&1 &
child=$!
unit=
cleanup() {
  if [[ -n "$unit" ]]; then systemctl --user stop "$unit" 2>/dev/null || true; fi
  kill "$child" 2>/dev/null || true
  wait "$child" 2>/dev/null || true
  echo "Temporary test data: $work"
}
trap cleanup EXIT
for i in {1..50}; do
  kill -0 "$child"
  read -r display signature < <(hyprctl instances -j | python3 -c '
import json, sys
print(next((i["wl_socket"] + " " + i["instance"] for i in json.load(sys.stdin)
            if i["pid"] == int(sys.argv[1])), ""))' "$child")
  if [[ -n "$signature" && -S "$XDG_RUNTIME_DIR/$display" ]]; then break; fi
  sleep 0.2
done
[[ -n "$signature" && -n "$display" && "$display" != "$parent_display" && "$signature" != "$parent_signature" ]]
export WAYLAND_DISPLAY="$display" HYPRLAND_INSTANCE_SIGNATURE="$signature"
sleep 1
./linux-live-wallpaper --help | grep -q 'Desktop: hyprland'
unit=$(python3 -c 'from core.hyprland import Hyprland; print(Hyprland().media)')
ffmpeg -v error -f lavfi -i testsrc2=size=320x180:rate=15 -t 2 "$work/sample.mp4"
id=$(./linux-live-wallpaper import-video "$work/sample.mp4")
./linux-live-wallpaper apply "$id"
[[ $(./linux-live-wallpaper status) == "$id" ]]
python3 -c 'from core.hyprland import Hyprland; Hyprland().pause(True)'
hyprctl output create headless LWMAUDIT
sleep 1
frame() { grim -o LWMAUDIT -t ppm - | sha256sum; }
paused=$(frame)
sleep 0.35
[[ "$paused" == "$(frame)" ]]
python3 -c 'from core.hyprland import Hyprland; Hyprland().pause(False)'
sleep 0.35
[[ "$paused" != "$(frame)" ]]
# Exercise the real still service without requiring an external fullscreen app.
./linux-live-wallpaper scene-options '{"fullscreen":"game"}'
LWM_DESKTOP=hyprland python3 - <<'PYTHON'
import subprocess
import time

from core.wallpaper.fullscreen import sync
from core.wallpaper.playback import Wallpaper

def capture():
    return subprocess.check_output(["grim", "-o", "LWMAUDIT", "-t", "ppm", "-"], timeout=4)

player = Wallpaper({})
video = player.current()
sync(player, True)
poster = player.state / "game-frame.png"
assert poster.is_file() and player.current() == str(poster)
# The compositor can still be fading in the new layer after service readiness.
deadline = time.monotonic() + 5
still = capture()
while time.monotonic() < deadline:
    time.sleep(0.35)
    current = capture()
    pixels = current.split(b"\n", 3)[-1]
    if current == still and len(set(pixels[::97])) > 32:
        break
    still = current
else:
    raise AssertionError("No stable, non-blank Gaming mode poster")
time.sleep(0.35)
assert still == capture()
sync(player, False)
assert player.current() == video
time.sleep(1)
frame = capture()
for _ in range(3):
    time.sleep(0.35)
    current = capture()
    assert current != frame and current != still
    frame = current
PYTHON
hyprctl output remove LWMAUDIT
[[ $(./linux-live-wallpaper status) == "$id" ]]
mv "$work/state/linux-live-wallpaper/playback.json" "$work/interrupted"
./linux-live-wallpaper toggle
if systemctl --user is-active --quiet "$unit"; then exit 1; fi
./linux-live-wallpaper apply "$id"
systemctl --user kill --signal=KILL "$unit"
sleep 1
[[ -z $(./linux-live-wallpaper status) ]]
./linux-live-wallpaper remove-video "$id"
[[ -s "$work/sample.mp4" ]]
echo PASS
