"""Author-defined scene properties exposed by linux-wallpaperengine."""

import math
import re
import subprocess

from core.wallpaper.state import WALLPAPER_ID, read_state, save_state, state_lock

KEY = re.compile(r"[A-Za-z0-9_.-]{1,128}")


def validate(values):
    if not isinstance(values, dict) or len(values) > 256:
        raise ValueError("Invalid scene properties")
    for key, value in values.items():
        if (not KEY.fullmatch(key) or not isinstance(value, str)
                or len(value) > 1024 or any(ord(c) < 32 for c in value)):
            raise ValueError("Invalid scene property")
    return values


def parse_listing(output):
    rows = []
    row = None
    for line in output.splitlines():
        entry = re.fullmatch(r"([A-Za-z0-9_.-]{1,128}) - (boolean|slider|combo|color)", line)
        if entry:
            row = {"key": entry[1], "kind": entry[2], "label": entry[1], "choices": []}
            rows.append(row)
            continue
        if not line.strip():
            row = None
        if row is None:
            continue
        field = re.fullmatch(r"\s+(Text|Value|Min|Max|Step):\s*(.*)", line)
        if field:
            name = "label" if field[1] == "Text" else field[1].lower()
            row[name] = field[2]
        elif row["kind"] == "combo":
            option = re.fullmatch(r"\s+([^=]+?)\s*=\s*(.*)", line)
            if option:
                row["choices"].append({"value": option[1], "label": option[2]})
    return [r for r in rows if "value" in r]


def normalize(row, value):
    kind = row["kind"]
    if kind == "boolean" and value in ("0", "1"):
        return value
    if kind == "combo" and value in [c["value"] for c in row["choices"]]:
        return value
    if kind == "slider":
        number = float(value)
        if math.isfinite(number) and float(row["min"]) <= number <= float(row["max"]):
            return str(number)
    if kind == "color":
        parts = [float(part) for part in value.replace(",", " ").split()]
        if len(parts) in (3, 4) and all(math.isfinite(p) and 0 <= p <= 1 for p in parts):
            return " ".join(map(str, parts))
    raise ValueError("Invalid property value")


def saved(state, key):
    return validate(read_state(state / "scene-properties.json").get(key, {}))


def inspect(player, key):
    if not WALLPAPER_ID.fullmatch(key):
        raise ValueError("Invalid wallpaper ID")
    item = player.item(key)
    if item["kind"] != "scene":
        raise ValueError("Expected scene")
    renderer, assets = player.scene_tools()
    result = subprocess.run([renderer, "--assets-dir", assets, "--list-properties", item["dir"]],
                            capture_output=True, text=True, timeout=15, check=True)
    rows = parse_listing(result.stdout + "\n" + result.stderr)
    return {"rows": rows, "values": saved(player.state, key)}


def update(player, key, values):
    if not WALLPAPER_ID.fullmatch(key):
        raise ValueError("Invalid wallpaper ID")
    validate(values)
    if values:
        rows = {row["key"]: row for row in inspect(player, key)["rows"]}
        values = {name: normalize(rows[name], value) for name, value in values.items()}
    with state_lock(player.state):
        path = player.state / "scene-properties.json"
        data = read_state(path)
        if values:
            data[key] = values
        else:
            data.pop(key, None)
        save_state(path, data)
