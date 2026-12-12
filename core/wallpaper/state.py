"""Read and atomically update wallpaper playback state."""

import json
import os
import tempfile


def read_state(path):
    try:
        return json.loads(path.read_text())
    except FileNotFoundError:
        return {}


def save_state(path, state):
    fd, pending = tempfile.mkstemp(prefix="playback.", dir=path.parent)
    try:
        with os.fdopen(fd, "w") as file:
            json.dump(state, file)
        os.replace(pending, path)
    finally:
        if os.path.exists(pending):
            os.unlink(pending)
