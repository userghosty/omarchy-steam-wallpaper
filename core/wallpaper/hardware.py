"""Discover DRM adapters and read available device-wide metrics."""

import re
import subprocess
from pathlib import Path

VENDORS = {"0x1002": "AMD", "0x10de": "NVIDIA", "0x8086": "Intel"}


def read_value(path):
    try:
        return path.read_text().strip()
    except OSError:
        return None


def number(path):
    value = read_value(path)
    try:
        result = int(value)
        return result if result >= 0 else None
    except (TypeError, ValueError):
        return None


def nvidia_metrics():
    try:
        output = subprocess.check_output(
            ["nvidia-smi", "--query-gpu=pci.bus_id,utilization.gpu,memory.used,memory.total",
             "--format=csv,noheader,nounits"], text=True, timeout=2, stderr=subprocess.DEVNULL)
    except (OSError, subprocess.SubprocessError):
        return {}
    result = {}
    for line in output.splitlines():
        fields = [field.strip() for field in line.split(",")]
        if len(fields) == 4:
            result[fields[0].lower()[-12:]] = [
                int(value) if value.isdigit() else None for value in fields[1:]]
    return result


def adapters(root=Path("/sys/class/drm")):
    result = []
    for card in sorted(root.glob("card*")):
        if not re.fullmatch(r"card\d+", card.name):
            continue
        device = card / "device"
        vendor = VENDORS.get(read_value(device / "vendor"))
        if vendor is None:
            continue
        busy = number(device / "gpu_busy_percent")
        used = number(device / "mem_info_vram_used")
        total = number(device / "mem_info_vram_total")
        result.append({
            "card": card.name,
            "vendor": vendor,
            "gpu": busy if busy is not None and busy <= 100 else None,
            "vram": round(used / 1048576) if used is not None else None,
            "vramTotal": round(total / 1048576) if total is not None else None,
        })
    if any(item["vendor"] == "NVIDIA" for item in result):
        metrics = nvidia_metrics()
        for item in result:
            if item["vendor"] != "NVIDIA":
                continue
            pci = (root / item["card"] / "device").resolve().name.lower()
            if pci in metrics:
                item["gpu"], item["vram"], item["vramTotal"] = metrics[pci]
    return result
