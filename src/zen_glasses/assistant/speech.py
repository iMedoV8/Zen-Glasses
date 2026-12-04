"""Check, hold and transcribe a single recording."""

from __future__ import annotations

import asyncio
import os
from collections.abc import Awaitable, Callable, Mapping
from contextlib import asynccontextmanager
from fractions import Fraction
from hashlib import sha256
from math import isfinite
from pathlib import Path
from shutil import rmtree
from tempfile import TemporaryDirectory
from threading import Lock
from typing import TYPE_CHECKING, Literal, Protocol

from anyio import CancelScope
from starlette.datastructures import UploadFile

from zen_glasses.assistant.cloud import CloudClient
from zen_glasses.memory.database import prepare_data_dir
from zen_glasses.video.uploads import _file_action

if TYPE_CHECKING:
    import numpy as np

MAX_UPLOAD_BYTES = 2 * 1024 * 1024
MAX_SECONDS = 15
WHISPER_SAMPLE_RATE = 16_000
# Synthetic voices, 2026-12-04: 18/28 to 27/28 wakes, 0/28 false wakes with the hint and padding.
WAKE_HOTWORDS = "Hey Zen"
WAKE_PAD_SECONDS = 0.5
AUDIO_SIGNATURES = {
    "webm": ((0, b"\x1a\x45\xdf\xa3"),),
    "ogg": ((0, b"OggS"),),
    "wav": ((0, b"RIFF"), (8, b"WAVE")),
    "m4a": ((4, b"ftyp"),),
}

# Systran/faster-whisper-small, revision 536b0662742c02347bc0e980a01041f333bce120.
WHISPER_SMALL_FILES = {
    "config.json": (2370, "b55496ac7940a7ae47d2c01eab40edfd8701feec1229d9cce3b40014383fb828"),
    "model.bin": (483546902, "3e305921506d8872816023e4c273e75d2419fb89b24da97b4fe7bce14170d671"),
    "tokenizer.json": (2203239, "fb7b63191e9bb045082c79fd742a3106a12c99513ab30df4a0d47fa6cb6fd0ab"),
    "vocabulary.txt": (459861, "34ce3fe1c5041027b3f8d42912270993f986dbc4bb34cf27f951e34a1e453913"),
}


class SpeechUnavailable(Exception):
    """Speech transcription could not return text."""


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


def decode_for_whisper(audio: Path) -> np.ndarray:
    try:
        import av
        import numpy as np
    except ImportError:
        raise ValueError("The audio could not be read.") from None

    chunks = []
    try:
        resampler = av.AudioResampler(format="s16", layout="mono", rate=WHISPER_SAMPLE_RATE)
        with av.open(str(audio), mode="r") as container:
            for frame in container.decode(audio=0):
                chunks.extend(part.to_ndarray().ravel() for part in resampler.resample(frame))
            chunks.extend(part.to_ndarray().ravel() for part in resampler.resample(None))
        return np.concatenate(chunks).astype(np.float32) / 32768.0
    except (av.error.FFmpegError, OSError, ValueError, IndexError, ZeroDivisionError):
        raise ValueError("The audio could not be read.") from None


def check_model_files(model_dir: Path, files: Mapping[str, tuple[int, str]] = WHISPER_SMALL_FILES) -> None:
    message = "The local speech model files do not match the pinned versions."
    try:
        for name, (size, _) in files.items():
            path = model_dir / name
            if not path.is_file() or path.stat().st_size != size:
                raise SpeechUnavailable(message)

        for name, (_, expected_hash) in files.items():
            digest = sha256()
            with (model_dir / name).open("rb") as file:
                while chunk := file.read(1024 * 1024):
                    digest.update(chunk)
            if digest.hexdigest() != expected_hash:
                raise SpeechUnavailable(message)
    except OSError:
        raise SpeechUnavailable(message) from None


class WhisperSpeech:
    def __init__(
        self,
        model_dir: Path,
        files: Mapping[str, tuple[int, str]] = WHISPER_SMALL_FILES,
        *,
        eager: bool = True,
    ):
        if not model_dir.is_dir():
            raise SpeechUnavailable("The local speech model folder is missing.")
        self._model_dir = model_dir
        self._files = files
        self._load_lock = Lock()
        self.model = self._load() if eager else None

    def _load(self):
        check_model_files(self._model_dir, self._files)
        from faster_whisper import WhisperModel

        return WhisperModel(str(self._model_dir), device="cpu", compute_type="int8", local_files_only=True)

    def transcribe(self, audio: Path) -> str:
        # Faster-whisper 1.2.1's decoder breaks with PyAV 19.
        # English skips language detection. One greedy guess instead of five is faster.
        return self.transcribe_samples(decode_for_whisper(audio))

    def transcribe_wake(self, audio: Path) -> str:
        return self.transcribe_samples(decode_for_whisper(audio), wake=True)

    def transcribe_samples(self, samples: np.ndarray, *, wake: bool = False) -> str:
        options = {}
        if wake:
            import numpy as np

            samples = np.pad(samples, int(WAKE_PAD_SECONDS * WHISPER_SAMPLE_RATE))
            options["hotwords"] = WAKE_HOTWORDS
        if self.model is None:
            with self._load_lock:
                if self.model is None:
                    self.model = self._load()
        segments, _ = self.model.transcribe(samples, language="en", beam_size=1, **options)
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
