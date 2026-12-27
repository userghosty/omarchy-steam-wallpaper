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
hyprctl output remove LWMAUDIT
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
