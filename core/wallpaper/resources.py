"""Sample only wallpaper layers on the current Hyprland session."""

import json
import os
import time
import subprocess
from pathlib import Path

from core.wallpaper.hardware import adapters


def renderer_layers(monitors):
    pids = set()
    overlap = False
    for monitor in monitors.values():
        local = {layer["pid"] for layers in monitor["levels"].values() for layer in layers
                 if layer.get("namespace") in ("owe-background", "linux-wallpaperengine", "linux-live-wallpaper", "desktop")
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


def cpu_ticks(pids):
    result = {}
    for pid in pids:
        try:
            fields = Path(f"/proc/{pid}/stat").read_text().rsplit(")", 1)[1].split()
            result[pid] = (int(fields[19]), int(fields[11]) + int(fields[12]))
        except (OSError, ValueError, IndexError):
            return {}
    return result


def cpu_usage(pids):
    start = time.monotonic()
    before = cpu_ticks(pids)
    time.sleep(0.2)
    after = cpu_ticks(pids)
    elapsed = time.monotonic() - start
    if not before or before.keys() != after.keys():
        return None
    if any(before[pid][0] != after[pid][0] or before[pid][1] > after[pid][1] for pid in before):
        return None
    ticks = sum(after[pid][1] - before[pid][1] for pid in before)
    return round(100 * ticks / os.sysconf("SC_CLK_TCK") / elapsed, 1)


def current_layers():
    return renderer_layers(json.loads(read_command("hyprctl", "layers", "-j")))


def sample(layers=None):
    pids, overlap = layers or current_layers()
    hardware = adapters()
    if not pids:
        return {"adapters": hardware}
    rss_kib = 0
    for pid in pids:
        try:
            status = Path(f"/proc/{pid}/status").read_text()
            rss_kib += int(next(line.split()[1] for line in status.splitlines()
                                if line.startswith("VmRSS:")))
        except (OSError, StopIteration, ValueError):
            rss_kib = None
            break
    result = {"ram": round(rss_kib / 1024) if rss_kib is not None else None, "overlap": overlap, "count": len(pids), "cpu": cpu_usage(pids), "adapters": hardware}
    try:
        result.update(gpu_usage(read_command("nvidia-smi", "pmon", "-s", "um", "-c", "1"), pids))
    except (OSError, subprocess.SubprocessError):
        pass
    return result
