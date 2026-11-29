"""Write small whole-picture JPEGs inside the private memory folder.

Links are never followed: each one is refused just before use. Only the owner can open the
memory folder (mode 700 on macOS and Linux), so no other user can swap a file for a link.
"""

import logging
import os
import re
import stat
import warnings
from datetime import UTC, date, datetime
from io import BytesIO
from pathlib import Path
from uuid import uuid4

import numpy as np
from PIL import Image

MAX_SIDE = 640
MAX_JPEG_BYTES = 2 * 1024 * 1024
logger = logging.getLogger(__name__)


def _is_link(path: Path) -> bool:
    # Windows folders can also be "junctions" (Python 3.12 and newer can tell).
    return path.is_symlink() or getattr(os.path, "isjunction", lambda _: False)(path)


def _is_plain_file(path: Path) -> bool:
    return stat.S_ISREG(os.lstat(path).st_mode)  # lstat looks at a link itself, not at its target


class Snapshots:
    def __init__(self, data_dir: Path):
        self._root = Path(data_dir) / "snapshots"

    @staticmethod
    def valid_date(value: str) -> bool:
        if not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", value):
            return False
        try:
            date.fromisoformat(value)
        except ValueError:
            return False
        return True

    @staticmethod
    def valid_file(value: str) -> bool:
        return re.fullmatch(r"[0-9a-f]{32}\.jpg", value) is not None

    def _day(self, day: str) -> Path:
        folder = self._root / day
        if _is_link(self._root) or _is_link(folder):
            raise OSError("A snapshot folder cannot be a link.")
        return folder

    def write(self, frame: np.ndarray, seen_at: datetime) -> str:
        """Save a small copy of a BGR picture. It gets its final name only when it is complete."""
        day = seen_at.astimezone(UTC).date().isoformat()
        name = f"{uuid4().hex}.jpg"
        picture = Image.fromarray(frame[:, :, ::-1])  # BGR from the brain to RGB for Pillow.
        picture.thumbnail((MAX_SIDE, MAX_SIDE), Image.Resampling.LANCZOS)

        folder = self._day(day)
        folder.mkdir(parents=True, exist_ok=True)
        temporary = folder / (name + ".tmp")
        output = temporary.open("xb")  # "x" refuses to open anything that already exists
        try:
            with output:
                picture.save(output, "JPEG")
                output.flush()
                os.fsync(output.fileno())  # on disk before the database can mention it
            os.replace(temporary, folder / name)
        except BaseException:
            temporary.unlink(missing_ok=True)
            raise
        return f"snapshots/{day}/{name}"

    def delete(self, relative: str) -> None:
        _, day, name = relative.split("/")
        if not self.valid_date(day) or not self.valid_file(name):
            raise ValueError("Invalid snapshot path.")
        try:
            self._delete_file(self._day(day) / name)
        except FileNotFoundError:
            pass

    @staticmethod
    def _delete_file(path: Path) -> None:
        if _is_plain_file(path):
            os.unlink(path)

    def read(self, day: str, name: str) -> bytes | None:
        """Return a saved snapshot, or None if it is not a small, complete JPEG."""
        if not self.valid_date(day) or not self.valid_file(name):
            return None
        try:
            path = self._day(day) / name
            if not _is_plain_file(path) or not 0 < path.stat().st_size <= MAX_JPEG_BYTES:
                return None
            data = path.read_bytes()
            with warnings.catch_warnings():
                warnings.simplefilter("error", Image.DecompressionBombWarning)
                with Image.open(BytesIO(data), formats=["JPEG"]) as image:
                    if max(image.size) > MAX_SIDE:
                        return None
                    image.load()
            return data
        except (
            OSError,
            ValueError,
            SyntaxError,
            Image.DecompressionBombError,
            Image.DecompressionBombWarning,
        ):
            return None

    def remove_unreferenced(self, kept: set[str]) -> None:
        """Delete generated files that no sighting names. Leave everything else alone."""
        if not self._root.is_dir() or _is_link(self._root):
            return
        for folder in self._root.iterdir():
            if self.valid_date(folder.name) and folder.is_dir() and not _is_link(folder):
                for path in folder.iterdir():
                    generated = self.valid_file(path.name.removesuffix(".tmp"))
                    if generated and f"snapshots/{folder.name}/{path.name}" not in kept:
                        try:
                            self._delete_file(path)
                        except OSError as exc:
                            # The next start tries again. Never log the file name.
                            logger.error("Snapshot removal failed: %s", type(exc).__name__)
