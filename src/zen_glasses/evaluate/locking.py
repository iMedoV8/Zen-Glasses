"""Let only one evaluation at a time change a results folder."""

import os
from contextlib import contextmanager
from pathlib import Path

LOCK_NAME = ".evaluation.lock"  # ignored by git, so it never makes the working tree unclean


@contextmanager
def lock_folder(folder: Path):
    """Wait for the folder's lock. The operating system releases it if the program crashes."""
    fd = os.open(Path(folder) / LOCK_NAME, os.O_RDWR | os.O_CREAT, 0o600)
    try:
        if os.name == "nt":
            import msvcrt

            msvcrt.locking(fd, msvcrt.LK_LOCK, 1)  # waits about 10 seconds, then raises OSError
        else:
            import fcntl

            fcntl.flock(fd, fcntl.LOCK_EX)
        yield
    finally:
        os.close(fd)
