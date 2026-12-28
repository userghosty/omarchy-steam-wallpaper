"""Drive a virtual mouse only inside the disposable Hyprland guest."""
import fcntl
import json
from pathlib import Path
import struct
import subprocess
import sys
import time


def emit(device, kind, code, value):
    device.write(struct.pack("llHHi", 0, 0, kind, code, value))


def click(x, y, button):
    with open("/dev/uinput", "wb", buffering=0) as device:
        # UI_SET_EVBIT, UI_SET_KEYBIT and UI_SET_RELBIT on x86_64.
        for request, value in [(100, 1), (100, 2), (101, 272), (101, 273), (102, 0), (102, 1)]:
            fcntl.ioctl(device, 0x40045500 + request, value)
        device.write(struct.pack("80sHHHHI", b"QA mouse", 3, 1, 1, 1, 0) + bytes(1024))
        fcntl.ioctl(device, 0x5501)  # UI_DEV_CREATE
        time.sleep(0.8)
        for _ in range(15):
            point = json.loads(subprocess.check_output(["hyprctl", "cursorpos", "-j"]))
            dx, dy = x - point["x"], y - point["y"]
            if abs(dx) < 3 and abs(dy) < 3:
                break
            emit(device, 2, 0, int(dx * 0.7))
            emit(device, 2, 1, int(dy * 0.7))
            emit(device, 0, 0, 0)
            time.sleep(0.12)
        else:
            raise RuntimeError("Pointer missed target")
        print("pointer", point)
        for value in [1, 0]:
            emit(device, 1, button, value)
            emit(device, 0, 0, 0)
            time.sleep(0.2)


if __name__ == "__main__":
    if "lwm_qa=1" not in Path("/proc/cmdline").read_text().split():
        sys.exit("Guest only")
    click(*map(int, sys.argv[1:]))
