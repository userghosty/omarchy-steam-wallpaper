"""Measure scene exports and reclaim only unchanged, detached plugin outputs."""

import hashlib
import json
import stat
from pathlib import Path

from core.paths import current_background
from core.wallpaper.state import read_state, save_state, state_lock


def signature(info):
    return [info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns, info.st_ctime_ns]


def remember(state, key, info):
    folder = state / "export-metadata"
    folder.mkdir(exist_ok=True)
    save_state(folder / (key + ".json"), {"signature": signature(info)})


def snapshot(state):
    from core.wallpaper.local import reference_id

    folder = state / "optimized"
    if folder.is_symlink():
        raise ValueError("Invalid export directory")
    playback = read_state(state / "playback.json")
    if not isinstance(playback, dict):
        raise ValueError("Invalid playback state")
    protected = {current_background().resolve()}
    for field in ("target", "restore"):
        value = playback.get(field, "")
        if not isinstance(value, str):
            raise ValueError("Invalid playback path")
        if value:
            protected.add(Path(value).resolve())
    for ref in (state / "videos").glob("local-*.json"):
        row = read_state(ref)
        if not isinstance(row, dict) or not isinstance(row.get("file"), str):
            raise ValueError("Invalid video reference")
        protected.add(Path(row["file"]).resolve())

    total = count = 0
    candidates = {}
    for path in sorted(folder.glob("*.mp4")):
        info = path.lstat()
        if not stat.S_ISREG(info.st_mode):
            continue
        total += info.st_size
        count += 1
        key = reference_id(path.resolve())
        if info.st_nlink != 1 or key == playback.get("id") or path.resolve() in protected:
            continue
        marker = state / "export-metadata" / (key + ".json")
        if not marker.is_file() or marker.is_symlink():
            continue
        record = read_state(marker)
        if isinstance(record, dict) and record.get("signature") == signature(info):
            candidates[path] = (marker, signature(info))
    stamp = [(p.name, sig) for p, (_, sig) in candidates.items()]
    token = hashlib.sha256(json.dumps(stamp).encode()).hexdigest() if stamp else ""
    return {"bytes": total, "files": count, "available": sum(sig[2] for _, sig in stamp),
            "token": token, "freedBytes": 0}, candidates


def storage(state, token=None):
    with state_lock(state):
        info, candidates = snapshot(state)
        if token is None:
            return info
        if not token or token != info["token"]:
            raise ValueError("Export selection changed")
        for path, (marker, expected) in candidates.items():
            if signature(path.lstat()) != expected:
                raise ValueError("Export changed")
            path.unlink()
            marker.unlink()
        result, _ = snapshot(state)
        result["freedBytes"] = info["available"]
        return result
