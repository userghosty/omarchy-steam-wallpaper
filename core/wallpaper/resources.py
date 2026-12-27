"""Sample only wallpaper layers on the current Hyprland session."""

import json
import subprocess
from pathlib import Path


def renderer_layers(monitors):
    pids = set()
    overlap = False
    for monitor in monitors.values():
        local = {layer["pid"] for layers in monitor["levels"].values() for layer in layers
                 if layer.get("namespace") in ("owe-background", "linux-wallpaperengine", "linux-live-wallpaper")
                 and isinstance(layer.get("pid"), int) and layer["pid"] > 0}
        overlap |= len(local) > 1
        pids.update(local)
    return pids, overlap


def gpu_usage(output, pids):
    columns = []
    rows = []
    for line in output.splitlines():
        fields = line.split()
        if fields[:2] == ["#", "gpu"]:
            columns = fields[1:]
        elif fields and fields[0].isdigit():
            row = dict(zip(columns, fields))
            if row.get("pid", "").isdigit() and int(row["pid"]) in pids:
                rows.append(row)
    if {int(row["pid"]) for row in rows} != pids:
        return {}
    result = {}
    for key in ("fb", "sm", "dec"):
        values = [row.get(key, "-") for row in rows]
        if values and all(value.isdigit() for value in values):
            if key == "fb" or len(rows) == 1:
                result[key] = sum(map(int, values))
    return result


def read_command(*args):
    return subprocess.check_output(args, timeout=3, text=True, stderr=subprocess.DEVNULL)


def sample():
    pids, overlap = renderer_layers(json.loads(read_command("hyprctl", "layers", "-j")))
    if not pids:
        return {}
    rss_kib = 0
    for pid in pids:
        status = Path(f"/proc/{pid}/status").read_text()
        rss_kib += int(next((line.split()[1] for line in status.splitlines()
                             if line.startswith("VmRSS:")), "0"))
    result = {"ram": round(rss_kib / 1024), "overlap": overlap, "count": len(pids)}
    try:
        result.update(gpu_usage(read_command("nvidia-smi", "pmon", "-s", "um", "-c", "1"), pids))
    except (OSError, subprocess.SubprocessError):
        pass
    return result
