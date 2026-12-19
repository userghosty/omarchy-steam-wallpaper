"""Measure the active wallpaper without mixing different playback sessions."""

import time

from core.paths import current_background
from core.wallpaper.resources import current_layers, sample


def summarize(frames):
    series = {}

    def add(device, label, unit, value):
        values = series.setdefault((device, label, unit), [])
        if value is not None:
            values.append(value)

    for frame in frames:
        for key, label, unit in (("cpu", "CPU", "%"), ("ram", "RAM", "MiB"),
                                 ("sm", "GPU", "%"), ("fb", "VRAM", "MiB")):
            add("", label, unit, frame.get(key))
        for card in frame["adapters"]:
            device = f'{card["vendor"]} {card["card"]}'
            add(device, "GPU", "%", card.get("gpu"))
            add(device, "VRAM", "MiB", card.get("vram"))

    return [{"device": device, "label": label, "unit": unit,
             "avg": round(sum(values) / len(values), 1) if values else None,
             "peak": max(values, default=None), "samples": len(values)}
            for (device, label, unit), values in series.items()]


def run(duration=15):
    layers = current_layers()
    if not layers[0]:
        return {"error": "benchInactive"}
    background = current_background().resolve()
    frames = []
    deadline = time.monotonic() + duration
    while time.monotonic() < deadline:
        start = time.monotonic()
        frames.append(sample(layers))
        time.sleep(max(0, min(deadline, start + 1) - time.monotonic()))
        if current_layers() != layers or current_background().resolve() != background:
            return {"error": "benchChanged"}
    return {"rows": summarize(frames), "overlap": layers[1]}
