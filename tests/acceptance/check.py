"""Validate guest outputs, keeping graphical review separate."""
import json
import subprocess
import sys
from pathlib import Path


def pixels(path):
    return subprocess.check_output([
        "ffmpeg", "-v", "error", "-i", str(path), "-pix_fmt", "rgb24", "-f", "rawvideo", "-"
    ])


def check_arch(folder):
    lines = (folder / "result-1").read_text().splitlines()
    reboot = (folder / "result-2").read_text().splitlines()
    objects = [json.loads(line) for line in lines if line.startswith("{")]
    first, second, scheduled, killed = [row["active"] for row in objects if "active" in row]
    assert first.startswith("local-") and second.startswith("local-") and first != second
    assert scheduled == first and killed == ""
    assert any("lastRotation" in row for row in objects)
    assert any(row.get("last") and row.get("enabled") for row in objects)
    assert "110" in reboot and json.dumps([first]) in reboot
    for line in ('["fullprobe",2]', '["QA2",1280,720]', "ipc-reopen=0", "renderer-restart=0"):
        assert line in lines, line
    assert "SIGKILL" in (folder / "user.log").read_text()
    for label in ("motion", "resumed", "poster"):
        a, b = [pixels(folder / f"{label}{suffix}.png") for suffix in ("", "2")]
        assert len(a) == len(b) == 1280 * 720 * 3
        changed = sum(a[i:i+3] != b[i:i+3] for i in range(0, len(a), 3))
        print(label, changed, "changed pixels")
        assert (changed == 0) == (label == "poster")


def check_omarchy(folder):
    lines = (folder / "result").read_text().splitlines()
    assert [s for s in lines if s in ("2.0.0", "3.0.0-beta.1")] == ["2.0.0", "3.0.0-beta.1", "2.0.0"]
    assert lines.count("ok") == 3 and "Desktop: omarchy" in lines
    assert not any("inotifywait" in line and line.split()[1:3] == ["1", "S"] for line in lines)
    assert lines.count('["1234567", "7654321"]') >= 3
    assert lines.count('[{"name": "QA", "ids": ["1234567"]}]') >= 4
    assert lines.count('{"fps": 60, "quality": "half", "configured": true}') >= 4
    assert pixels(folder / "panel.png") != pixels(folder / "panel-open.png")


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Run without -O")
    root = Path(sys.argv[1])
    if (root / "result-1").exists():
        check_arch(root)
    else:
        check_omarchy(root)
    print("Guest assertions passed")
