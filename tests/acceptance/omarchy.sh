#!/bin/bash
[[ $0 == /qa/probe && $HOME == /home/qa ]] || exit 1
cd /home/qa
exec >result 2>&1
export OMARCHY_PATH=/usr/share/omarchy
systemctl --user import-environment WAYLAND_DISPLAY HYPRLAND_INSTANCE_SIGNATURE XDG_CURRENT_DESKTOP OMARCHY_PATH
mkdir -p .config/omarchy/plugins .local/state/omarchy/current
cp "$OMARCHY_PATH/config/omarchy/shell.json" .config/omarchy/
ln -s "$OMARCHY_PATH/themes/tokyo-night" .local/state/omarchy/current/theme
tar xf /qa/v2.tar.gz; tar xf /qa/candidate.tar.gz
id=kaba4ok.live-wallpaper
p=.config/omarchy/plugins/$id
mv v2 "$p"
plugin(){ python "$p/plugin.py" "$@"; }
shell(){
    systemd-run --user --collect --unit=qa-panel --property=KillMode=control-group \
        /usr/bin/qs -n -p "$OMARCHY_PATH/shell"
    sleep 4
    omarchy-shell shell ping
}
stop(){
    systemctl --user stop qa-panel.service
    sleep 1
    ps -C inotifywait -o pid,ppid,state,args
}
readback(){
    jq -r .version "$p/manifest.json"
    plugin favorites
    plugin collections
    plugin render-settings
    plugin status --json
}
plugin favorites add 1234567
plugin collections create QA 1234567
plugin render-settings 60 half
readback
shell
omarchy-plugin-enable "$id" --section right
sleep 2
grim before.png
stop
mv "$p" v2
mv candidate "$p"
readback
shell
grim panel.png
python /qa/mouse.py 1150 14 273; sleep 2; grim panel-open.png
python /qa/mouse.py 1150 14 273; sleep 1
linux-live-wallpaper --help
linux-live-wallpaper >standalone.log 2>&1 &
manager=$!
sleep 4
linux-live-wallpaper favorites add 7654321
plugin favorites
grim both.png
pgrep -a inotifywait
linux-live-wallpaper --quit
wait "$manager"
stop
mv "$p" candidate
mv v2 "$p"
readback
shell
grim rollback.png
stop
journalctl --user -b --no-pager >user.log
touch done-1
