"""Check and receive a temporary video without blocking the event loop on disk."""

import asyncio
import os
import re
from collections.abc import AsyncIterable, Callable
from contextlib import contextmanager, suppress
from pathlib import Path
from time import monotonic
from uuid import uuid4

MP4_BRANDS = {b"isom", b"iso2", b"iso3", b"iso4", b"iso5", b"iso6", b"mp41", b"mp42", b"avc1", b"M4V "}
MAX_UPLOAD_BYTES = 200 * 1024 * 1024
VIDEO_TIMEOUT = 3600
HEADER_BYTES = 12
UPLOAD_NAME = re.compile(r"[0-9a-f]{32}\.mp4")


class InvalidVideoType(ValueError):
    """The upload lacks a matching MP4 or MOV header."""


class UploadTooLarge(ValueError):
    """The body exceeds the byte limit."""


class UploadCleanupError(OSError):
    """An incomplete upload could not be deleted."""


def has_video_header(prefix: bytes, content_type: str | None) -> bool:
    """Check that the first 12 bytes have a brand matching the declared type."""
    if len(prefix) < HEADER_BYTES or prefix[4:8] != b"ftyp":
        return False
    brand = prefix[8:12]
    if content_type == "video/quicktime":
        return brand == b"qt  "
    return content_type == "video/mp4" and brand in MP4_BRANDS


@contextmanager
def _upload_directory(path: Path):
    fd = os.open(path, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        yield fd
    finally:
        os.close(fd)


def delete_upload(path: Path) -> None:
    """Remove a generated upload by name, without following links."""
    if not UPLOAD_NAME.fullmatch(path.name):
        raise ValueError("Invalid upload name.")
    with suppress(FileNotFoundError), _upload_directory(path.parent) as fd:
        os.unlink(path.name, dir_fd=fd)


def remove_leftover_uploads(directory: Path) -> None:
    """Remove only generated uploads at startup."""
    with suppress(FileNotFoundError), _upload_directory(directory) as fd:
        for name in os.listdir(fd):
            if UPLOAD_NAME.fullmatch(name):
                with suppress(FileNotFoundError):
                    os.unlink(name, dir_fd=fd)


class _UploadFile:
    def __init__(self, path: Path):
        self.path = path
        self.created = False
        self.file = None

    def write(self, *parts: bytes | memoryview) -> None:
        if self.file is None:
            self.path.parent.mkdir(mode=0o700, exist_ok=True)
            with _upload_directory(self.path.parent) as directory:
                flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW
                fd = os.open(self.path.name, flags, 0o600, dir_fd=directory)
                self.created = True
            try:
                self.file = os.fdopen(fd, "wb")
            except BaseException:
                os.close(fd)
                raise
        for part in parts:
            self.file.write(part)

    def close(self) -> None:
        if self.file is not None:
            self.file.close()

    def abort(self) -> None:
        try:
            self.close()
        finally:
            if self.created:
                try:
                    delete_upload(self.path)
                except OSError:
                    raise UploadCleanupError("Could not remove incomplete upload.") from None


async def _file_action(action, *args) -> None:
    work = asyncio.create_task(asyncio.to_thread(action, *args))
    try:
        await asyncio.shield(work)
    except asyncio.CancelledError:
        # A cancelled await does not stop the disk write.
        while not work.done():
            with suppress(asyncio.CancelledError):
                await asyncio.shield(work)
        work.result()
        raise


def _time_left(deadline: float, clock: Callable[[], float]) -> float:
    remaining = deadline - clock()
    if remaining <= 0:
        raise TimeoutError("Video upload timed out.")
    return remaining


async def save_upload(
    chunks: AsyncIterable[bytes | bytearray],
    content_type: str | None,
    directory: Path,
    *,
    file_name: str | None = None,
    deadline: float | None = None,
    clock: Callable[[], float] = monotonic,
) -> Path:
    """Save a checked body to a new private file and remove it on failure."""
    if file_name is None:
        file_name = f"{uuid4().hex}.mp4"
    if not UPLOAD_NAME.fullmatch(file_name):
        raise ValueError("Invalid upload name.")
    if deadline is None:
        deadline = clock() + VIDEO_TIMEOUT
    writer = _UploadFile(directory / file_name)
    received = 0
    prefix = bytearray()
    body = aiter(chunks)
    try:
        while True:
            try:
                chunk = await asyncio.wait_for(anext(body), _time_left(deadline, clock))
            except StopAsyncIteration:
                break
            _time_left(deadline, clock)
            received += len(chunk)
            if received > MAX_UPLOAD_BYTES:
                raise UploadTooLarge("Video upload is too large.")
            if prefix is not None:
                needed = HEADER_BYTES - len(prefix)
                prefix.extend(chunk[:needed])
                if len(prefix) < HEADER_BYTES:
                    continue
                header = bytes(prefix)
                if not has_video_header(header, content_type):
                    raise InvalidVideoType("Expected an MP4 or MOV video.")
                await _file_action(writer.write, header, memoryview(chunk)[needed:])
                prefix = None
            elif chunk:
                await _file_action(writer.write, chunk)
        if prefix is not None:
            raise InvalidVideoType("Video header is too short.")
        await _file_action(writer.close)
        _time_left(deadline, clock)
    except BaseException:
        await _file_action(writer.abort)
        raise
    return writer.path
