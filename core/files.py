"""Non-truncating locks and atomic writes for private application files."""

import os
import stat
import tempfile
from pathlib import Path


def lock_file(path):
    fd = os.open(path, os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW | os.O_NONBLOCK, 0o600)
    if not stat.S_ISREG(os.fstat(fd).st_mode):
        os.close(fd)
        raise ValueError("Invalid lock file")
    return os.fdopen(fd, "r+")


def write_bytes(path, data):
    fd, pending = tempfile.mkstemp(dir=path.parent)
    try:
        with os.fdopen(fd, "wb") as file:
            file.write(data)
        os.replace(pending, path)
    finally:
        Path(pending).unlink(missing_ok=True)
