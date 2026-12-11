"""Read and write generated JPEGs inside the private memory folder.

Links are never followed: each one is refused just before use. Only the owner can open the
memory folder (mode 700 on macOS and Linux), so no other user can swap a file for a link.
"""

import logging
import os
import re
import stat
import warnings
from collections.abc import Callable, Iterator
from datetime import UTC, date, datetime
from errno import EEXIST, ENOTEMPTY
from io import BytesIO
from pathlib import Path
from typing import BinaryIO, Literal
from uuid import uuid4

import numpy as np
from PIL import Image

MAX_SIDE = 640
MAX_ENTITY_ID = 2**63 - 1
CLOSEUP_SIZE = (256, 256)
MAX_JPEG_BYTES = 2 * 1024 * 1024
logger = logging.getLogger(__name__)


def _is_link(path: Path) -> bool:
    # Windows folders can also be "junctions" (Python 3.12 and newer can tell).
    return path.is_symlink() or getattr(os.path, "isjunction", lambda _: False)(path)


def _is_plain_file(path: Path) -> bool:
    return stat.S_ISREG(os.lstat(path).st_mode)  # lstat looks at a link itself, not at its target


class _Pictures:
    directory: str
    valid_folder: Callable[[str], bool]
    valid_size: Callable[[tuple[int, int]], bool]

    def __init__(self, data_dir: Path):
        self._root = Path(data_dir) / self.directory

    @staticmethod
    def valid_file(value: str) -> bool:
        return re.fullmatch(r"[0-9a-f]{32}\.jpg", value) is not None

    def _folder(self, group: str) -> Path:
        if not self.valid_folder(group):
            raise ValueError("Invalid picture folder.")
        folder = self._root / group
        if _is_link(self._root) or _is_link(folder):
            raise OSError("A picture folder cannot be a link.")
        return folder

    def _write(self, group: str, write: Callable[[BinaryIO], None]) -> str:
        name = f"{uuid4().hex}.jpg"
        folder = self._folder(group)
        temporary = folder / (name + ".tmp")
        destination = folder / name
        output = temporary.open("xb")  # "x" refuses anything that already exists
        try:
            with output:
                write(output)
                output.flush()
                os.fsync(output.fileno())  # on disk before the database can mention it
            if os.path.lexists(destination):
                raise FileExistsError("A picture already has the generated name.")
            os.replace(temporary, destination)
        except BaseException:
            temporary.unlink(missing_ok=True)
            raise
        return f"{self.directory}/{group}/{name}"

    def delete(self, relative: str) -> None:
        try:
            self._delete_file(self._path(relative))
        except FileNotFoundError:
            pass

    def _path(self, relative: str) -> Path:
        root, group, name = relative.split("/")
        if root != self.directory or not self.valid_file(name):
            raise ValueError("Invalid picture path.")
        return self._folder(group) / name

    def file_state(self, relative: str) -> Literal["file", "missing", "left"]:
        try:
            return "file" if _is_plain_file(self._path(relative)) else "left"
        except FileNotFoundError:
            return "missing"
        except (OSError, ValueError):
            return "left"

    @staticmethod
    def _delete_file(path: Path) -> None:
        if _is_plain_file(path):
            os.unlink(path)

    def _valid_jpeg(self, data: bytes) -> bool:
        with warnings.catch_warnings():
            warnings.simplefilter("error", Image.DecompressionBombWarning)
            with Image.open(BytesIO(data), formats=["JPEG"]) as image:
                if not self.valid_size(image.size):
                    return False
                image.load()
        return True

    def read(self, group: str, name: str) -> bytes | None:
        """Return a small, complete JPEG from a generated picture path."""
        if not self.valid_folder(group) or not self.valid_file(name):
            return None
        try:
            path = self._folder(group) / name
            if not _is_plain_file(path) or not 0 < path.stat().st_size <= MAX_JPEG_BYTES:
                return None
            data = path.read_bytes()
            return data if self._valid_jpeg(data) else None
        except (
            OSError,
            ValueError,
            SyntaxError,
            Image.DecompressionBombError,
            Image.DecompressionBombWarning,
        ):
            return None

    def _removal_error(self, exc: OSError) -> None:
        # The next start tries again. Never log the file name.
        label = "Snapshot" if self.directory == "snapshots" else "Close-up"
        logger.error("%s removal failed: %s", label, type(exc).__name__)

    def _children(self, folder: Path) -> Iterator[Path]:
        try:
            if not _is_link(folder) and folder.is_dir():
                yield from folder.iterdir()
        except OSError as exc:
            self._removal_error(exc)

    def remove_unreferenced(self, kept: set[str], *, kept_folders: set[str] | None = None) -> None:
        """Delete generated files that no row names. Leave everything else alone."""
        for folder in self._children(self._root):
            if not self.valid_folder(folder.name):
                continue
            try:
                if _is_link(folder) or not folder.is_dir():
                    continue
                for path in self._children(folder):
                    generated = self.valid_file(path.name.removesuffix(".tmp"))
                    if generated and f"{self.directory}/{folder.name}/{path.name}" not in kept:
                        try:
                            self._delete_file(path)
                        except OSError as exc:
                            self._removal_error(exc)
                if kept_folders is not None and folder.name not in kept_folders:
                    folder.rmdir()
            except FileNotFoundError:
                pass
            except OSError as exc:
                if exc.errno not in {EEXIST, ENOTEMPTY}:
                    self._removal_error(exc)


class Snapshots(_Pictures):
    directory = "snapshots"

    @staticmethod
    def valid_date(value: str) -> bool:
        if not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", value):
            return False
        try:
            date.fromisoformat(value)
        except ValueError:
            return False
        return True

    valid_folder = valid_date

    @staticmethod
    def valid_size(size: tuple[int, int]) -> bool:
        return max(size) <= MAX_SIDE

    def write(self, frame: np.ndarray, seen_at: datetime) -> str:
        """Save a small BGR picture with its final name only when it is complete."""
        day = seen_at.astimezone(UTC).date().isoformat()
        picture = Image.fromarray(frame[:, :, ::-1])  # BGR from the brain to RGB for Pillow.
        picture.thumbnail((MAX_SIDE, MAX_SIDE), Image.Resampling.LANCZOS)
        self._folder(day).mkdir(parents=True, exist_ok=True)
        return self._write(day, lambda output: picture.save(output, "JPEG"))


class Closeups(_Pictures):
    directory = "examples"

    @staticmethod
    def valid_folder(value: str) -> bool:
        return bool(re.fullmatch(r"[1-9][0-9]{0,18}", value)) and int(value) <= MAX_ENTITY_ID

    @staticmethod
    def valid_size(size: tuple[int, int]) -> bool:
        return size == CLOSEUP_SIZE

    def create_folder(self, entity_id: int) -> bool:
        folder = self._folder(str(entity_id))
        self._root.mkdir(exist_ok=True)
        try:
            folder.mkdir()
            return True
        except FileExistsError:
            if not folder.is_dir() or _is_link(folder):
                raise
            return False

    def remove_empty_folder(self, entity_id: int) -> None:
        self._folder(str(entity_id)).rmdir()

    def write(self, entity_id: int, jpeg: bytes) -> str:
        if not 0 < len(jpeg) <= MAX_JPEG_BYTES or not self._valid_jpeg(jpeg):
            raise ValueError("Expected a 256 × 256 JPEG close-up.")
        return self._write(str(entity_id), lambda output: output.write(jpeg))
