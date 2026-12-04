"""Follow one object and make examples in the picture thread."""

from collections.abc import Callable
from dataclasses import dataclass
from io import BytesIO
from threading import Event, Lock

import cv2
import numpy as np
from PIL import Image

from zen_glasses.perception.fingerprints import read_fingerprint
from zen_glasses.perception.matcher import ObjectMatcher
from zen_glasses.perception.tracker import MAX_MISSED_FRAMES, MIN_OVERLAP, Box, iou

TEACH_SECONDS = 10
DOT_GRACE_SECONDS = 1.5
DOT_FRAMES = 3
DOT_RADIUS = 0.12  # Fraction of the shorter side of the picture.
MIN_SIDE = 64
MIN_SHARPNESS = 50
DUPLICATE_OVERLAP = 0.95  # Starting rule for almost identical boxes. It has not been measured.
LOST = "I lost track of the item. Try again with just that item in view."
TIMEOUT = "I did not get 10 clear pictures in time. Try again."
DOT_NOT_FOUND = (
    "I couldn't find it on the dot. Hold it closer, or use a common word like bottle, cup, phone or keys."
)
MODEL_FAILURE = "I could not make examples for the item. Try again."


def _centre_distance_squared(box: Box, x: float, y: float) -> float:
    x1, y1, x2, y2 = box
    return ((x1 + x2) / 2 - x) ** 2 + ((y1 + y2) / 2 - y) ** 2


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
    def __init__(self, clock: Callable[[], float], *, allow_kind_switch: bool = True):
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
        self._allow_kind_switch = allow_kind_switch
        self._saw_dot = Event()
        self._dot_track: tuple[int, str] | None = None
        self._dot_streak = 0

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

    def timeout_message(self) -> str:
        return TIMEOUT if self.box is not None or self._saw_dot.is_set() else DOT_NOT_FOUND

    def _dot_target(
        self, boxes: list[Box], kinds: list[str], ids: list[int], width: int, height: int, left: float
    ) -> int | None:
        x, y = width / 2, height / 2
        radius_squared = (DOT_RADIUS * min(width, height)) ** 2
        candidates = []
        for index, box in enumerate(boxes):
            x1, y1, x2, y2 = box
            distance = _centre_distance_squared(box, x, y)
            if distance <= radius_squared or (x1 <= x <= x2 and y1 <= y <= y2):
                candidates.append((distance, index))
        if not candidates:
            self._dot_streak = 0
            return None
        self._saw_dot.set()
        if not self._allow_kind_switch:
            return None
        _, nearest = min(candidates)
        track = (ids[nearest], kinds[nearest])
        self._dot_streak = self._dot_streak + 1 if track == self._dot_track else 1
        self._dot_track = track
        if self._dot_streak >= DOT_FRAMES or left <= TEACH_SECONDS - DOT_GRACE_SECONDS:
            return nearest
        return None

    def follow(
        self, boxes: list[Box], kinds: list[str], ids: list[int], width: int, height: int, left: float
    ) -> tuple[Box | None, str | None]:
        same_kind = [i for i, kind in enumerate(kinds) if kind == self.kind]
        if self.box is None:
            if same_kind:
                nearest = min(
                    same_kind, key=lambda i: _centre_distance_squared(boxes[i], width / 2, height / 2)
                )
            else:
                nearest = self._dot_target(boxes, kinds, ids, width, height, left)
                if nearest is None:
                    return None, None
                self.kind = kinds[nearest]
                same_kind = [i for i, kind in enumerate(kinds) if kind == self.kind]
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
    previous_kind: str | None = None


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
