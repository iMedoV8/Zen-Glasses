"""Serialize and atomically save evaluation outputs."""

import os
from contextlib import contextmanager
from pathlib import Path
from tempfile import NamedTemporaryFile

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


def write_atomic(path, contents):
    with NamedTemporaryFile(dir=path.parent, delete=False) as temporary:
        temp_path = Path(temporary.name)
        try:
            temporary.write(contents.encode("utf-8"))
            temporary.close()
            os.replace(temp_path, path)
        finally:
            temp_path.unlink(missing_ok=True)
