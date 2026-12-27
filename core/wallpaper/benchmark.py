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


def run(duration=15, cancelled=None):
    layers = current_layers()
    if not layers[0]:
        return {"error": "benchInactive"}
    background = current_background().resolve()
    frames = []
    deadline = time.monotonic() + duration
    while time.monotonic() < deadline:
        if cancelled and cancelled():
            return {"error": "benchChanged"}
        start = time.monotonic()
        frames.append(sample(layers))
        time.sleep(max(0, min(deadline, start + 1) - time.monotonic()))
        if current_layers() != layers or current_background().resolve() != background:
            return {"error": "benchChanged"}
    return {"rows": summarize(frames), "overlap": layers[1]}


def recommend(rows, config):
    """Use only wallpaper averages with enough readings, never whole-card load."""
    usage = {r["label"]: r["avg"] for r in rows
             if not r["device"] and r["samples"] >= 5 and r["avg"] is not None}
    cpu, gpu = usage.get("CPU"), usage.get("GPU")
    if cpu is None and gpu is None:
        return "benchUnknown", None
    if (cpu or 0) < 20 and (gpu or 0) < 25:
        return "benchKeep", None
    fps, quality = config.get("fps"), config.get("quality", "full")
    if fps is None or fps > 30:
        fps = 30
    elif (gpu or 0) >= 25 and quality != "quarter":
        quality = "half" if quality == "full" else "quarter"
    elif fps > 15:
        fps = 15
    else:
        return "benchMinimum", None
    return "benchTry", {"fps": fps, "quality": quality}


def revision(player):
    try:
        return str(player.playback.stat().st_mtime_ns)
    except FileNotFoundError:
        return ""


def measure(player):
    stamp = revision(player)
    result = run()
    if "error" in result:
        return result
    state = player.read_playback()
    if stamp != revision(player):
        return {"error": "benchChanged"}
    if not stamp or not state.get("id") or player.active() != state["id"]:
        return dict(result, advice="benchUnmanaged")
    kind = state.get("kind")
    result.update(stamp=stamp, item=state["id"], undo="beforeTune" in state)
    if state.get("scene", {}).get("layout"):
        return dict(result, advice="benchUnmanaged")
    if result["overlap"]:
        return result
    if kind not in ("scene", "video") or kind not in state:
        advice, proposal = recommend(result["rows"], {})
        return dict(result, advice="benchReapply" if proposal else advice)
    if kind == "scene":
        from core.wallpaper.comparison import versions
        result["versions"] = versions(player.state, state["id"])
    config = state[kind]
    advice, proposal = recommend(result["rows"], config)
    result.update(advice=advice, proposal=proposal, current=config,
                  record=kind == "scene" and advice in ("benchTry", "benchMinimum"))
    return result


def tune(player, stamp, args):
    from core.errors import ExitCode
    from core.wallpaper.state import state_lock

    with state_lock(player.state):
        state = player.read_playback()
        if not stamp or revision(player) != stamp or not state.get("id") or player.active() != state["id"]:
            return ExitCode.FAILURE
        kind = state["kind"]
        if args == ["undo"]:
            return player.apply(state["id"], override=state["beforeTune"])
        fps, quality = args
        config = dict(state[kind], fps=int(fps), quality=quality)
        return player.apply(state["id"], override=config, before=state.get("beforeTune", state[kind]))
