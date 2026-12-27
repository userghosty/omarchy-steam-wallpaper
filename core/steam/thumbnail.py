"""Give Qt a seekable file for animated Steam thumbnails."""

import hashlib
import os
import re
import subprocess
import tempfile
from pathlib import Path
from urllib.parse import urlsplit

from core.paths import storage
from core.steam.catalog import THUMB_HOSTS

MAX_IMAGE = 8 * 1024 * 1024
CACHE_BUDGET = 128 * 1024 * 1024


def trim_cache(folder, keep):
    files = []
    for path in folder.glob("*.thumb"):
        if not re.fullmatch(r"[a-f0-9]{64}\.thumb", path.name) or path.is_symlink():
            continue
        try:
            stat = path.stat()
        except FileNotFoundError:
            continue
        files.append((stat.st_mtime_ns, path, stat.st_size))
    total = sum(size for _, _, size in files)
    for _, path, size in sorted(files):
        if total <= CACHE_BUDGET:
            break
        if path != keep:
            path.unlink(missing_ok=True)
            total -= size


def fetch(url):
    parsed = urlsplit(url)
    if parsed.scheme != "https" or parsed.netloc not in THUMB_HOSTS or len(url) > 1024:
        raise ValueError("Invalid thumbnail URL")
    folder = Path(os.environ.get("XDG_CACHE_HOME") or Path.home() / ".cache") / storage() / "thumbnails"
    folder.mkdir(mode=0o700, parents=True, exist_ok=True)
    target = folder / (hashlib.sha256(url.encode()).hexdigest() + ".thumb")
    if target.is_file() and not target.is_symlink():
        target.touch()
        return target.as_uri()
    data = subprocess.check_output([
        "curl", "--silent", "--fail", "--globoff", "--proto", "=https",
        "--max-filesize", str(MAX_IMAGE), "--max-time", "12", url
    ], timeout=14)
    if not data.startswith((b"GIF87a", b"GIF89a", b"\xff\xd8\xff", b"\x89PNG", b"RIFF")):
        raise ValueError("Invalid thumbnail content")
    with tempfile.NamedTemporaryFile(dir=folder, delete=False) as pending:
        try:
            pending.write(data)
            pending.flush()
            os.replace(pending.name, target)
        finally:
            Path(pending.name).unlink(missing_ok=True)
    trim_cache(folder, target)
    return target.as_uri()
