"""Check, hold and transcribe a single recording."""

import asyncio
import os
from collections.abc import Awaitable, Callable
from contextlib import asynccontextmanager
from fractions import Fraction
from math import isfinite
from pathlib import Path
from shutil import rmtree
from tempfile import TemporaryDirectory
from typing import Literal, Protocol

from anyio import CancelScope
from starlette.datastructures import UploadFile

from zen_glasses.assistant.cloud import CloudClient
from zen_glasses.memory.database import prepare_data_dir
from zen_glasses.video.uploads import _file_action

MAX_UPLOAD_BYTES = 2 * 1024 * 1024
MAX_SECONDS = 15
AUDIO_SIGNATURES = {
    "webm": ((0, b"\x1a\x45\xdf\xa3"),),
    "ogg": ((0, b"OggS"),),
    "wav": ((0, b"RIFF"), (8, b"WAVE")),
    "m4a": ((4, b"ftyp"),),
}


class SpeechUnavailable(Exception):
    """Neither speech service could return text."""


class AudioTooLarge(ValueError):
    """The recording is too large or long."""


class InvalidAudio(ValueError):
    """The recording has an unsupported header or cannot be decoded."""


class LocalSpeech(Protocol):
    def transcribe(self, audio: Path) -> str: ...

    def duration(self, audio: Path) -> float: ...


def audio_duration(audio: Path) -> float:
    try:
        import av
    except ImportError:
        raise ValueError("The audio could not be read.") from None

    # Exact sample counts keep a 15-second recording within the limit.
    elapsed = Fraction()
    try:
        with av.open(str(audio), mode="r") as container:
            for frame in container.decode(audio=0):
                elapsed += Fraction(frame.samples, frame.sample_rate)
                if elapsed > MAX_SECONDS + 0.5:
                    break
    except (av.error.FFmpegError, OSError, ValueError, IndexError, ZeroDivisionError):
        raise ValueError("The audio could not be read.") from None
    if elapsed <= 0:
        raise ValueError("The audio could not be read.")
    return float(elapsed)


class WhisperSpeech:
    def __init__(self, model_dir: Path):
        if not model_dir.is_dir():
            raise SpeechUnavailable("The local speech model folder is missing.")
        from faster_whisper import WhisperModel

        # Verify the pinned model file hashes when the model is added in step 8.
        self.model = WhisperModel(str(model_dir), device="cpu", compute_type="int8", local_files_only=True)

    def transcribe(self, audio: Path) -> str:
        segments, _ = self.model.transcribe(str(audio))
        return " ".join(segment.text.strip() for segment in segments).strip()

    @staticmethod
    def duration(audio: Path) -> float:
        return audio_duration(audio)


def _write_audio(path: Path, contents: bytearray) -> None:
    descriptor = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
    with os.fdopen(descriptor, "wb") as file:
        file.write(contents)


class VoiceUploads:
    def __init__(self, data_dir: Path):
        self.directory = data_dir / "voice-tmp"

    def clean_leftovers(self) -> None:
        if not self.directory.exists() and not self.directory.is_symlink():
            return
        prepare_data_dir(self.directory)
        for path in self.directory.iterdir():
            if path.is_symlink() or not path.is_dir():
                path.unlink()
            else:
                rmtree(path)

    @asynccontextmanager
    async def save(self, upload: UploadFile):
        contents = bytearray()
        while chunk := await upload.read(64 * 1024):
            if len(contents) + len(chunk) > MAX_UPLOAD_BYTES:
                raise AudioTooLarge("The audio upload is too large.")
            contents.extend(chunk)
        extension = next(
            (
                kind
                for kind, signatures in AUDIO_SIGNATURES.items()
                if all(contents.startswith(signature, offset) for offset, signature in signatures)
            ),
            None,
        )
        if extension is None:
            raise InvalidAudio("Send a WebM, Ogg, WAV or M4A recording.")

        await asyncio.to_thread(prepare_data_dir, self.directory)
        with TemporaryDirectory(dir=self.directory) as folder:
            path = Path(folder) / f"audio.{extension}"
            with CancelScope(shield=True):
                await _file_action(_write_audio, path, contents)
            yield path


class SpeechToText:
    def __init__(
        self,
        cloud: CloudClient,
        local: LocalSpeech | None,
        cloud_usable: Callable[[], Awaitable[bool]],
        timeout: float = 5.0,
        *,
        call_cloud: Callable[[Callable[..., object], Path], Awaitable[object]] | None = None,
    ):
        self.cloud = cloud
        self.local = local
        self.cloud_usable = cloud_usable
        self.timeout = timeout
        self.call_cloud = call_cloud

    async def transcribe(self, audio: Path) -> tuple[str, Literal["cloud", "laptop"]]:
        duration = self.local.duration if self.local is not None else audio_duration
        try:
            seconds = await asyncio.to_thread(duration, audio)
        except ValueError:
            raise InvalidAudio("The audio could not be read.") from None
        if not isfinite(seconds) or seconds <= 0:
            raise InvalidAudio("The audio could not be read.")
        if seconds > MAX_SECONDS:
            raise AudioTooLarge("Recordings can be at most 15 seconds.")

        if await self.cloud_usable():
            text = await self._transcribe_cloud(audio)
            if isinstance(text, str):
                return text.strip(), "cloud"

        if self.local is None:
            raise SpeechUnavailable
        try:
            return (await asyncio.to_thread(self.local.transcribe, audio)).strip(), "laptop"
        except Exception:
            raise SpeechUnavailable from None

    async def _transcribe_cloud(self, audio: Path) -> object:
        if self.call_cloud is not None:
            return await self.call_cloud(self.cloud.transcribe, audio)
        try:
            return await asyncio.wait_for(
                asyncio.to_thread(self.cloud.transcribe, audio, self.timeout), self.timeout
            )
        except Exception:
            return None
