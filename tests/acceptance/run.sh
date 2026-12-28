#!/bin/bash
# Reuse a prepared lab. Only temporary guest snapshots receive writes.
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
lab=$(realpath "${1:?expected lab directory and arch or omarchy}")
mode=${2:?expected arch or omarchy}
[[ $mode == arch || $mode == omarchy ]] || exit 2
run=$(mktemp -d "$lab/$mode-XXXXXXXX")
echo "$run"
mkdir "$run/input"
cp "$here"/{control,login,test.lua,mouse.py} "$run/input/"
cp "$here/$mode.sh" "$run/input/probe"
if [[ -n ${3:-} ]]; then
    cp "$3" "$run/input/"
else
    cp "$lab/payload/"*.pkg.tar.zst "$run/input/"
fi
if [[ $mode == omarchy ]]; then
    cp "$lab/om/"{candidate.tar.gz,v2.tar.gz,omarchy.zst,settings.zst,font.zst} "$run/input/"
else
    cp "$lab/payload/"{probe,second}.mp4 "$run/input/"
fi
cd "$run"
tar -cf payload.tar -C input .
truncate -s 48M evidence.raw
export LD_LIBRARY_PATH="$lab/tools/usr/lib" QEMU_MODULE_DIR="$lab/tools/usr/lib/qemu"
timeout 200 "$lab/tools/usr/bin/qemu-system-x86_64" -L "$lab/tools/usr/share/qemu" \
    -machine q35,accel=kvm -cpu host -smp 2 -m 2100 -nic none -display none -vga virtio -serial stdio -monitor none \
    -kernel "$lab"/boot/usr/lib/modules/*/vmlinuz \
    -append "lwm_qa=1 root=/dev/vda rootfstype=ext4 panic=1 rw init=/qa/init console=tty0 console=ttyS0 loglevel=3 systemd.firstboot=no systemd.mask=serial-getty@ttyS0.service systemd.wants=getty@tty1.service systemd.show_status=false" \
    -drive "file=$lab/arch.img,format=raw,if=virtio,snapshot=on" \
    -drive file=evidence.raw,format=raw,if=virtio \
    -drive file=payload.tar,format=raw,if=virtio,readonly=on >serial.log 2>&1
unset LD_LIBRARY_PATH QEMU_MODULE_DIR
mkdir evidence
tar xf evidence.raw -C evidence
if [[ $mode == arch ]]; then
    grep -q "removal OK" serial.log
    grep -qx "renderer-restart=0" evidence/result-1
    test -s evidence/generated.png
    cmp -s evidence/motion.png evidence/motion2.png && exit 1
    test -s evidence/restart.png
else
    grep -q 'Enabled and moved kaba4ok.live-wallpaper' evidence/result
    test -s evidence/panel-open.png
    test -s evidence/both.png
fi
python "$here/check.py" "$run/evidence"
echo "Evidence captured. Review screenshots and logs before accepting."
