"""Install pinned portable tools into new per-user directories only."""

import hashlib
import os
import platform
import shutil
import signal
import subprocess
import tarfile
import tempfile
from pathlib import Path

from core.paths import find_tool, portable_tool


PACKAGES = {
    "steamcmd": {
        "name": "Valve SteamCMD",
        "url": "https://steamcdn-a.akamaihd.net/client/installer/steamcmd_linux.tar.gz",
        "size": 2428561,
        "sha256": "cebf0046bfd08cf45da6bc094ae47aa39ebf4155e5ede41373b579b8f1071e7c",
        "required": 32 * 1024**2,
    },
    "renderer": {
        "name": "linux-wallpaperengine v0.9.12 · Generic Portable",
        "url": ("https://github.com/WallpaperEngineLover/linux-wallpaperengine-kde/releases/"
                "download/v0.9.12/linux-wallpaperengine-generic-portable-x86_64.tar.gz"),
        "size": 290071428,
        "sha256": "4041846e8bd8d7822c7175be8c785a05fd5988c3b2418126f4c39ed00b6364a4",
        "required": 1152 * 1024**2,
    },
}


class InstallError(Exception):
    pass


def plan(tool, settings):
    package = PACKAGES[tool]
    target = portable_tool(tool)
    if settings.get(tool):
        raise InstallError("installConfigured")
    if target.parent.exists() or target.parent.is_symlink() or find_tool(
            settings, tool, "steamcmd" if tool == "steamcmd" else target.name):
        raise InstallError("installExists")
    if platform.machine() != "x86_64" or not hasattr(tarfile, "data_filter"):
        raise InstallError("installPlatform")
    if not shutil.which("curl"):
        raise InstallError("installCurl")
    return dict(package, destination=str(target.parent))


def download(package, path):
    try:
        subprocess.run(["curl", "-q", "--fail", "--silent", "--show-error", "--location",
                        "--proto", "=https", "--proto-redir", "=https", "--connect-timeout", "15",
                        "--max-time", "600", "--max-filesize", str(package["size"]),
                        "--output", str(path), package["url"]], check=True, timeout=610)
    except (OSError, subprocess.SubprocessError) as error:
        raise InstallError("installNetwork") from error


def unpack(package, archive, folder, launcher):
    digest = hashlib.sha256()
    with archive.open("rb") as stream:
        while chunk := stream.read(1024 * 1024):
            digest.update(chunk)
    if digest.hexdigest() != package["sha256"]:
        raise InstallError("installChecksum")
    try:
        with tarfile.open(archive, "r:gz") as tar:
            tar.extractall(folder, filter="data")
    except (tarfile.TarError, EOFError) as error:
        raise InstallError("installArchive") from error
    entries = list(folder.iterdir())
    if len(entries) == 1 and entries[0].is_dir() and not entries[0].is_symlink():
        folder = entries[0]
    entry = folder / launcher
    if entry.is_symlink() or not entry.is_file() or not os.access(entry, os.X_OK):
        raise InstallError("installArchive")
    return folder


def install(tool, settings):
    package = plan(tool, settings)
    target = portable_tool(tool)
    base = target.parent.parent
    base.mkdir(parents=True, exist_ok=True)
    if shutil.disk_usage(base).free < package["required"]:
        raise InstallError("installSpace")
    with tempfile.TemporaryDirectory(dir=base, prefix=".wallpaper-") as tmp:
        archive = Path(tmp) / "download.tar.gz"
        download(package, archive)
        folder = unpack(package, archive, Path(tmp) / "files", target.name)
        if target.parent.exists() or target.parent.is_symlink():
            raise InstallError("installExists")
        folder.rename(target.parent)
    return str(target)


def confirmed_install(tool, settings):
    def cancel(signum, frame):
        raise InstallError("installCancelled")

    previous = signal.signal(signal.SIGTERM, cancel)
    try:
        return install(tool, settings)
    finally:
        signal.signal(signal.SIGTERM, previous)
