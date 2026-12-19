"""Repeat isolated recording and recovery cases in one Linux process."""

import gc
import os
import sys
import tracemalloc
import unittest
from contextlib import redirect_stdout
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

CASES = (
    "test_recording.RecordingTests.test_record_twice_then_trim_twice",
    "test_recording.RecordingTests.test_cancel_during_pipe_write",
    "test_recording.RecordingTests.test_renderer_never_writes_frames",
    "test_recording.RecordingTests.test_low_disk_space",
    "test_process_cleanup.ProcessCleanupTests",
    "test_playback_regressions.RestartAndRecoveryTests",
    "test_playback_regressions.FullscreenModeTests",
)


def sample():
    gc.collect()
    children = Path(f"/proc/self/task/{os.getpid()}/children").read_text().split()
    if children:
        raise RuntimeError(f"Unreaped children: {children}")
    fds = len(os.listdir("/proc/self/fd"))
    rss = int(Path("/proc/self/statm").read_text().split()[1]) * os.sysconf("SC_PAGE_SIZE")
    return fds, rss // 1024, tracemalloc.get_traced_memory()[0] // 1024


def main(rounds):
    tracemalloc.start()
    with open(os.devnull, "w") as sink:
        for index in range(rounds + 1):
            with redirect_stdout(sink):
                suite = unittest.defaultTestLoader.loadTestsFromNames(CASES)
                result = unittest.TextTestRunner(stream=sink).run(suite)
            if not result.wasSuccessful() or result.skipped:
                raise RuntimeError((result.errors, result.failures, result.skipped))
            fds, rss, heap = sample()
            print(f"round={index} cases={result.testsRun} fds={fds} rssKiB={rss} heapKiB={heap}", flush=True)
            if index == 0:
                baseline = fds
            elif fds != baseline:
                raise RuntimeError("File descriptor count changed")


if __name__ == "__main__":
    main(int(sys.argv[1]) if len(sys.argv) > 1 else 10)
