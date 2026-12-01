"""Sample decoded video pictures and search them for taught items."""

from __future__ import annotations

import os
from collections.abc import Callable, Generator, Iterable, Iterator
from contextlib import ExitStack, contextmanager
from dataclasses import dataclass
from math import floor, isfinite
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from pathlib import Path

    import cv2
    import numpy as np

    from zen_glasses.perception.pipeline import ItemDetection, PerceptionPipeline

MAX_VIDEO_SECONDS = 120
MAX_FRAME_RATE = 240
MAX_VIDEO_FRAMES = MAX_VIDEO_SECONDS * MAX_FRAME_RATE
MAX_FRAME_PIXELS = 12_000_000
MAX_MISSING_SECONDS = 1
PICTURES_PER_SECOND = 4
SLOT_EPSILON = 1e-9
MAX_PICTURE_SIDE = 640


@dataclass(frozen=True)
class VideoPicture:
    video_time: float
    picture: np.ndarray
    items: tuple[ItemDetection, ...]


def sample_frames(
    frames: Iterable[tuple[float, np.ndarray]], *, duration: float, frame_rate: float
) -> Generator[tuple[float, np.ndarray], None, None]:
    """Keep the first picture in each quarter second from frames in video-time order."""
    if not 1 <= frame_rate <= MAX_FRAME_RATE:
        raise ValueError("Invalid video frame rate.")
    if not 0 < duration <= MAX_VIDEO_SECONDS:
        raise ValueError("Invalid video duration.")
    last_slot = -1
    last_time = None
    for count, (video_time, frame) in enumerate(frames, 1):
        if count > MAX_VIDEO_FRAMES:
            raise ValueError("Video exceeds the frame count limit.")
        if not isfinite(video_time) or video_time < 0 or (last_time is not None and video_time <= last_time):
            raise ValueError("Invalid frame time.")
        if video_time >= MAX_VIDEO_SECONDS:
            raise ValueError("Video exceeds the time limit.")
        height, width = frame.shape[:2]
        if height * width > MAX_FRAME_PIXELS:
            raise ValueError("Picture exceeds the pixel limit.")
        last_time = video_time
        slot = floor(PICTURES_PER_SECOND * video_time + SLOT_EPSILON)
        if slot > last_slot:
            last_slot = slot
            yield video_time, frame

    # The final picture covers one more frame interval after its timestamp.
    if last_time is None or last_time + 1 / frame_rate + MAX_MISSING_SECONDS < duration:
        raise ValueError("Video ended early.")


def _read_frames(
    capture: cv2.VideoCapture, frame_rate: float, before_read: Callable[[], None] | None
) -> Iterator[tuple[float, np.ndarray]]:
    for index in range(MAX_VIDEO_FRAMES):
        if before_read is not None:
            before_read()
        ok, frame = capture.read()
        if not ok:
            return
        yield index / frame_rate, frame

    # Check for a frame beyond the limit without retrieving its pixels.
    if before_read is not None:
        before_read()
    if capture.grab():
        raise ValueError("Video exceeds the frame count limit.")


@contextmanager
def open_video(
    path: Path, *, before_read: Callable[[], None] | None = None
) -> Iterator[Iterator[tuple[float, np.ndarray]]]:
    """Read sampled frames from one local MP4/MOV capture and always close it."""
    import cv2

    with ExitStack() as cleanup:
        for key, value in (
            ("OPENCV_FFMPEG_CAPTURE_OPTIONS", "input_format;mov|protocol_whitelist;file"),
            ("OPENCV_FFMPEG_LOGLEVEL", "-8"),
        ):
            if key in os.environ:
                cleanup.callback(os.environ.__setitem__, key, os.environ[key])
            else:
                cleanup.callback(os.environ.pop, key, None)
            os.environ[key] = value
        log = cv2 if hasattr(cv2, "setLogLevel") else cv2.utils.logging
        cleanup.callback(log.setLogLevel, log.getLogLevel())
        log.setLogLevel(0)
        capture = cv2.VideoCapture(str(path.absolute()), cv2.CAP_FFMPEG)
        cleanup.callback(capture.release)
        if not capture.isOpened():
            raise ValueError("Cannot read this MP4 or MOV video.")
        width = capture.get(cv2.CAP_PROP_FRAME_WIDTH)
        height = capture.get(cv2.CAP_PROP_FRAME_HEIGHT)
        if not isfinite(width) or not isfinite(height) or width < 1 or height < 1:
            raise ValueError("Invalid video dimensions.")
        if width * height > MAX_FRAME_PIXELS:
            raise ValueError("Video exceeds the pixel limit.")
        frame_rate = capture.get(cv2.CAP_PROP_FPS)
        frame_count = capture.get(cv2.CAP_PROP_FRAME_COUNT)
        duration = frame_count / frame_rate if frame_rate else 0
        frames = sample_frames(
            _read_frames(capture, frame_rate, before_read), duration=duration, frame_rate=frame_rate
        )
        cleanup.callback(frames.close)
        yield frames


def _copy_picture(frame: np.ndarray) -> np.ndarray:
    height, width = frame.shape[:2]
    longest_side = max(height, width)
    if longest_side <= MAX_PICTURE_SIDE:
        return frame.copy()

    import cv2

    scale = MAX_PICTURE_SIDE / longest_side
    size = max(1, round(width * scale)), max(1, round(height * scale))
    return cv2.resize(frame, size, interpolation=cv2.INTER_AREA)


def recognize_frames(
    frames: Iterable[tuple[float, np.ndarray]], pipeline: PerceptionPipeline
) -> Iterator[VideoPicture]:
    """Yield each chosen picture with all its confirmed items in pipeline order."""
    for video_time, frame in frames:
        result = pipeline.process(frame, arrived_at=video_time)
        confirmed = tuple(
            item for item in result.items if item.entity_id is not None and item.confirmed_since is not None
        )
        if confirmed:
            yield VideoPicture(video_time, _copy_picture(frame), confirmed)
