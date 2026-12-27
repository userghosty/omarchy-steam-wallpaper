"""Run the Omarchy background watcher only for the lifetime of its controller."""

import ctypes
import os
import signal
import sys


def main(directory):
    parent = os.getppid()
    if parent == 1:
        return
    # Linux clears the parent-death signal on fork, but keeps it across exec.
    libc = ctypes.CDLL(None, use_errno=True)
    pr_set_pdeathsig = 1
    if libc.prctl(pr_set_pdeathsig, signal.SIGTERM, 0, 0, 0) != 0:
        error = ctypes.get_errno()
        raise OSError(error, os.strerror(error))
    if os.getppid() != parent:
        return
    os.execlp("inotifywait", "inotifywait", "-qm", "-e", "moved_to,create", "--format", "%f", directory)


if __name__ == "__main__":
    main(sys.argv[1])
