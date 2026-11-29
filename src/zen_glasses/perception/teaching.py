"""Follow one object and make examples in the picture thread."""

from collections.abc import Callable
from dataclasses import dataclass
from io import BytesIO
from threading import Event, Lock

import cv2
import numpy as np
from PIL import Image

from zen_glasses.perception.matcher import ObjectMatcher
from zen_glasses.perception.tracker import MAX_MISSED_FRAMES, MIN_OVERLAP, Box, iou

TEACH_SECONDS = 10
MIN_SIDE = 64
MIN_SHARPNESS = 50
DUPLICATE_OVERLAP = 0.95  # Starting rule for almost identical boxes. It has not been measured.
LOST = "I lost track of the item. Try again with just that item in view."
TIMEOUT = "I did not get 10 clear pictures in time. Try again."
MODEL_FAILURE = "I could not make examples for the item. Try again."


def read_fingerprint(blob: bytes, dim: int) -> np.ndarray:
    if not isinstance(blob, bytes) or len(blob) != dim * 4:
        raise ValueError("Wrong fingerprint length.")
    vector = np.frombuffer(blob, dtype="<f4")
    if not np.isfinite(vector).all() or not vector.any():
        raise ValueError("Invalid fingerprint.")
    return vector


def make_fingerprint(model: ObjectMatcher, rgb: np.ndarray) -> bytes:
    vectors = np.asarray(model.embedder.embed([rgb]), dtype="<f4")
    if vectors.shape != (1, model.gallery.dim):
        raise ValueError("Wrong fingerprint shape.")
    blob = vectors.tobytes()
    read_fingerprint(blob, model.gallery.dim)
    return blob


def decode_closeup(jpeg: bytes) -> np.ndarray:
    with Image.open(BytesIO(jpeg), formats=["JPEG"]) as picture:
        return np.asarray(picture.convert("RGB"))


class Capture:
    def __init__(self, clock: Callable[[], float]):
        self.clock = clock
        self.cancelled = Event()
        self.complete = Event()
        self._timing = Lock()
        self._deadline: float | None = None
        self._first = True
        self.kind: str
        self.track_id: int | None = None
        self.box: Box | None = None
        self._missed = 0
        self._alone = True  # no other object of this kind has been seen

    def registered(self) -> None:
        with self._timing:
            self._deadline = self.clock() + TEACH_SECONDS

    def seconds_left(self) -> float | None:
        with self._timing:
            return None if self._deadline is None else self._deadline - self.clock()

    def before_prompts(self) -> bool:
        with self._timing:
            if self._deadline is not None and self.clock() >= self._deadline:
                return False
            if self._first:
                self._deadline = None  # Loading detector words can take seconds.
            return True

    def after_prompts(self) -> None:
        with self._timing:
            if self._first:
                self._deadline = self.clock() + TEACH_SECONDS
                self._first = False

    def follow(
        self, boxes: list[Box], kinds: list[str], ids: list[int], width: int, height: int
    ) -> tuple[Box | None, str | None]:
        same_kind = [i for i, kind in enumerate(kinds) if kind == self.kind]
        if self.box is None:
            if not same_kind:
                return None, None
            nearest = min(
                same_kind,
                key=lambda i: (
                    (boxes[i][0] + boxes[i][2] - width) ** 2 + (boxes[i][1] + boxes[i][3] - height) ** 2
                ),
            )
            self.track_id, self.box = ids[nearest], boxes[nearest]

        possible = [i for i in same_kind if iou(self.box, boxes[i]) >= MIN_OVERLAP]
        tracked = next((i for i in possible if ids[i] == self.track_id), None)
        if any(tracked is None or iou(boxes[tracked], boxes[i]) < DUPLICATE_OVERLAP for i in same_kind):
            self._alone = False
        if tracked is None or any(iou(boxes[tracked], boxes[i]) < DUPLICATE_OVERLAP for i in possible):
            self._missed += 1
            return None, LOST if self._missed > MAX_MISSED_FRAMES else None
        if self._missed and not self._alone:
            # The tracker can give this ID to another object after a gap. We cannot tell them apart.
            return None, LOST
        self._missed = 0
        self.box = boxes[tracked]
        return self.box, None


@dataclass(frozen=True)
class CaptureUpdate:
    capture: Capture
    example: tuple[bytes, dict[str, tuple[str, bytes]]] | None = None
    error: str | None = None


def make_example(
    capture: Capture, crop: np.ndarray, models: dict[str, ObjectMatcher]
) -> CaptureUpdate | None:
    gray = cv2.cvtColor(crop, cv2.COLOR_RGB2GRAY)
    if cv2.Laplacian(gray, cv2.CV_64F).var() < MIN_SHARPNESS:
        return None
    output = BytesIO()
    Image.fromarray(crop).save(output, "JPEG")
    jpeg = output.getvalue()
    rgb = decode_closeup(jpeg)
    fingerprints = {key: (model.name, make_fingerprint(model, rgb)) for key, model in models.items()}
    return CaptureUpdate(capture, (jpeg, fingerprints))
