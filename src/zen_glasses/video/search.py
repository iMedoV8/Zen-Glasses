"""Sample decoded video pictures and search them for taught items."""

from __future__ import annotations

from collections.abc import Iterable, Iterator
from dataclasses import dataclass
from math import floor
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    import numpy as np

    from zen_glasses.perception.pipeline import ItemDetection, PerceptionPipeline

MAX_VIDEO_SECONDS = 120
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
) -> Iterator[tuple[float, np.ndarray]]:
    """Keep the first picture in each quarter second from frames in video-time order."""
    last_slot = -1
    last_time = None
    for video_time, frame in frames:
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
