#!/bin/bash
[[ $0 == /qa/probe && $HOME == /home/qa ]] || exit 1
cd /home/qa
phase=1; test -f /qa/restarting && phase=2
exec >"result-$phase" 2>&1
app=linux-live-wallpaper
systemctl --user import-environment WAYLAND_DISPLAY HYPRLAND_INSTANCE_SIGNATURE XDG_CURRENT_DESKTOP
hyprctl monitors -j | jq -c '.[]|[.name,.width,.height]'
$app --help
if [[ $phase == 2 ]]; then
    $app ui-scale; $app favorites
    $app >restart.log 2>&1 &
    sleep 3
    grim restart.png
    timeout 5 $app --quit
    touch done-2
    exit
fi
$app >catalog.log 2>&1 &
pid=$!
sleep 3
grim catalog.png
python /qa/mouse.py 882 67 272; sleep 1; grim settings.png
timeout 5 $app; echo ipc-reopen=$?
kill -KILL "$pid"
wait "$pid"
$app >recover.log 2>&1 &
sleep 3
grim recovered.png
timeout 5 $app --quit
sleep 1
$app ui-scale 110
cp /qa/*.mp4 .
set -x
one=$(timeout 10 $app import-video "file://$PWD/probe.mp4")
two=$(timeout 10 $app import-video "file://$PWD/second.mp4")
echo "$one $two"
$app favorites add "$one"
$app apply "$one"; echo apply=$?
$app status --json
systemctl --user list-units 'linux-live*' --no-pager
sleep 1; grim motion.png; sleep .6; grim motion2.png
$app scene-options '{"fullscreen":"game"}'
# Hold the last fullscreen state across window removal to sample the poster.
foot -F -a manualprobe sh -c "sleep 15" >manual.log 2>&1 &
window=$!
sleep 2
$app fullscreen-sync
kill "$window"
sleep 2
grim poster.png; sleep .6; grim poster2.png
$app fullscreen-sync; sleep 1
$app >automatic.log 2>&1 &
sleep 2
python /qa/mouse.py 1207 72 272
sleep 1; grim hidden.png
foot -F -a fullprobe sh -c 'sleep 10' >foot.log 2>&1 &
fp=$!
sleep 2
hyprctl clients -j|jq -c '.[]|[.class,.fullscreen]'
sleep 1
ls .local/state/linux-live-wallpaper/*frame*
cp .local/state/linux-live-wallpaper/game-frame.png generated.png
grim full.png; kill "$fp"; sleep .3; grim leaving.png
sleep 2; grim resumed.png; sleep .5; grim resumed2.png
timeout 5 $app --quit
$app collections create Test "$one"
$app collections add Test "$two"
$app playlist Test ordered 1
$app playlist-tick; $app playlist-tick; $app playlist; $app status --json; $app playlist off
$app schedule set "$(date +%H:%M)" wallpaper "$one"
$app schedule on; $app schedule-tick; $app schedule-tick; $app schedule; $app status --json
$app schedule off
systemctl --user kill --signal=KILL "linux-live-wallpaper-media-*.service"
sleep 1
$app status --json
$app apply "$one"; echo renderer-restart=$?
sleep 1; grim service-restart.png
hyprctl output create headless QA2
sleep 2; hyprctl monitors -j | jq -c ".[]|[.name,.width,.height]"
grim dual.png
hyprctl output remove QA2
timeout 15 $app toggle
journalctl --user -b --no-pager >user.log
touch done-1
