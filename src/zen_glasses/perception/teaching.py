"""Follow one object and make examples in the picture thread."""

from collections import Counter
from collections.abc import Callable
from dataclasses import dataclass
from io import BytesIO
from threading import Event, Lock
from typing import Literal

import cv2
import numpy as np
from PIL import Image

from zen_glasses.perception.fingerprints import read_fingerprint
from zen_glasses.perception.gallery import Gallery
from zen_glasses.perception.matcher import ObjectMatcher
from zen_glasses.perception.tracker import MIN_OVERLAP, Box, iou

TEACH_SECONDS = 10
# Item teaching starting values, not measured.
IDLE_SECONDS = 30
MAX_SECONDS = 180
REFIND_SIMILARITY = 0.6
SAME_VIEW_SIMILARITY = 0.97
REFIND_PICTURES = 2
DOT_GRACE_SECONDS = 1.5
DOT_FRAMES = 3
DOT_RADIUS = 0.12  # Fraction of the shorter side of the picture.
MIN_SIDE = 64
MIN_SHARPNESS = 50
DUPLICATE_OVERLAP = 0.95  # Starting rule for almost identical boxes. It has not been measured.
IDLE_TIMEOUT = "I didn't get a new picture for 30 seconds. Try again."
MAX_TIMEOUT = "Teaching took too long. Try again."
MODEL_FAILURE = "I could not make examples for the item. Try again."
TeachingHint = Literal["too_small", "blurry", "same_view", "lost", "two_items"]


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
        self._missed = 0  # Used by face capture.
        self._alone = True
        self._paused = False
        self._refind_track: int | None = None
        self._refind_streak = 0
        self._views: Gallery | None = None
        self._started: float | None = None
        self._last_kept = 0.0
        self._longest_gap = 0.0
        self._seen = 0
        self._kept = 0
        self._skipped: Counter[TeachingHint] = Counter()
        self._committing = False
        self._allow_kind_switch = allow_kind_switch
        self._dot_track: tuple[int, str] | None = None
        self._dot_streak = 0

    def registered(self) -> None:
        with self._timing:
            self._deadline = self.clock() + TEACH_SECONDS

    def registered_item(self) -> None:
        with self._timing:
            self._started = self._last_kept = self.clock()
            self._deadline = self._started + IDLE_SECONDS

    def _item_expiry(self, now: float) -> str | None:
        cap = self._started + MAX_SECONDS
        if self._deadline is not None and self._deadline < cap and now >= self._deadline:
            return IDLE_TIMEOUT
        if now >= cap:
            return MAX_TIMEOUT
        return None

    def seconds_left(self) -> float | None:
        with self._timing:
            now = self.clock()
            if self._started is not None:
                cap = self._started + MAX_SECONDS
                if self._deadline is None:
                    return 0 if now >= cap else None
                return min(self._deadline, cap) - now
            return None if self._deadline is None else self._deadline - now

    def before_prompts(self) -> bool:
        with self._timing:
            if self._item_expiry(self.clock()) is not None:
                return False
            if self._first:
                self._deadline = None  # Loading detector words does not use the idle window.
            return True

    def after_prompts(self) -> None:
        with self._timing:
            if self._first:
                self._last_kept = self.clock()
                self._deadline = self._last_kept + IDLE_SECONDS
                self._first = False

    def timeout_message(self) -> str:
        with self._timing:
            return self._item_expiry(self.clock()) or IDLE_TIMEOUT

    def cancel_item(self) -> bool:
        with self._timing:
            if self._committing:
                return False
            self.cancelled.set()
            return True

    def begin_item_commit(self) -> bool:
        with self._timing:
            if self.cancelled.is_set():
                return False
            # The store calls this at its final check inside the transaction.
            self._committing = True
            return True

    def counts(self) -> str:
        with self._timing:
            now = self.clock()
            started = self._started if self._started is not None else now
            gap = self._longest_gap
            if self._started is not None and not self.complete.is_set():
                gap = max(gap, now - self._last_kept)
            return (
                f"seen={self._seen} kept={self._kept} "
                f"too_small={self._skipped['too_small']} blurry={self._skipped['blurry']} "
                f"same_view={self._skipped['same_view']} lost={self._skipped['lost']} "
                f"two_items={self._skipped['two_items']} longest_gap={gap:.1f}s took={now - started:.1f}s"
            )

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
        if not self._allow_kind_switch:
            return None
        _, nearest = min(candidates)
        track = (ids[nearest], kinds[nearest])
        self._dot_streak = self._dot_streak + 1 if track == self._dot_track else 1
        self._dot_track = track
        if self._dot_streak >= DOT_FRAMES or left <= IDLE_SECONDS - DOT_GRACE_SECONDS:
            return nearest
        return None

    def follow(
        self,
        boxes: list[Box],
        kinds: list[str],
        ids: list[int],
        width: int,
        height: int,
        left: float,
        matches: Callable[[int], bool],
    ) -> tuple[int | None, TeachingHint | None]:
        def distance(index: int) -> float:
            return _centre_distance_squared(boxes[index], width / 2, height / 2)

        same_kind = [i for i, kind in enumerate(kinds) if kind == self.kind]
        if self.box is None:
            nearest = (
                min(same_kind, key=distance)
                if same_kind
                else self._dot_target(boxes, kinds, ids, width, height, left)
            )
            if nearest is None:
                return None, "lost"
            self.kind = kinds[nearest]
            same_kind = [i for i, kind in enumerate(kinds) if kind == self.kind]
            self.track_id, self.box = ids[nearest], boxes[nearest]

        overlapping = [i for i in same_kind if iou(self.box, boxes[i]) >= MIN_OVERLAP]
        tracked = next((i for i in overlapping if ids[i] == self.track_id), None)
        if tracked is None and self._views is None:
            # With no reference yet, choose the nearest box of the original kind again.
            tracked = min(same_kind, key=distance, default=None)
            overlapping = [
                i for i in same_kind if tracked is not None and iou(boxes[tracked], boxes[i]) >= MIN_OVERLAP
            ]
        ambiguous = tracked is not None and any(
            iou(boxes[tracked], boxes[i]) < DUPLICATE_OVERLAP for i in overlapping
        )
        if tracked is not None and not ambiguous and not self._paused:
            self.track_id, self.box = ids[tracked], boxes[tracked]
            return tracked, None
        if self._views is None:
            return None, "two_items" if ambiguous else "lost"

        self._paused = True
        radius_squared = (DOT_RADIUS * min(width, height)) ** 2
        nearby = sorted(
            (i for i in same_kind if i in overlapping or distance(i) <= radius_squared), key=distance
        )
        candidates = []
        for index in nearby:
            if all(iou(boxes[index], boxes[other]) < DUPLICATE_OVERLAP for other in candidates):
                candidates.append(index)
                if len(candidates) == 2:
                    break
        passing = [index for index in candidates if matches(index)]
        if len(passing) != 1:
            self._refind_track = None
            self._refind_streak = 0
            return None, "two_items" if passing else "lost"

        (index,) = passing
        track = ids[index]
        self._refind_streak = self._refind_streak + 1 if track == self._refind_track else 1
        self._refind_track = track
        if self._refind_streak < REFIND_PICTURES:
            return None, "lost"
        self._paused = False
        self._refind_track = None
        self._refind_streak = 0
        self.track_id, self.box = track, boxes[index]
        return index, None

    def similarity(self, vector: np.ndarray) -> float:
        return self._views.best_match(vector)[1] if self._views is not None else 0.0

    def record(self, update: "CaptureUpdate", vector: np.ndarray | None) -> "CaptureUpdate | None":
        with self._timing:
            if self.cancelled.is_set():
                return None
            now = self.clock()
            self._seen += 1
            if (expired := self._item_expiry(now)) is not None:
                return CaptureUpdate(self, error=expired)
            if update.hint is not None:
                self._skipped[update.hint] += 1
            if vector is not None:
                if self._views is None:
                    self._views = Gallery(len(vector))
                self._views.add(1, vector[None])
                self._kept += 1
                self._longest_gap = max(self._longest_gap, now - self._last_kept)
                self._last_kept = now
                self._deadline = now + IDLE_SECONDS
            return update


@dataclass(frozen=True)
class CaptureUpdate:
    capture: Capture
    example: tuple[bytes, dict[str, tuple[str, bytes]]] | None = None
    error: str | None = None
    previous_kind: str | None = None
    hint: TeachingHint | None = None


def is_sharp(crop: np.ndarray) -> bool:
    gray = cv2.cvtColor(crop, cv2.COLOR_RGB2GRAY)
    return cv2.Laplacian(gray, cv2.CV_64F).var() >= MIN_SHARPNESS


def make_closeup(crop: np.ndarray) -> tuple[bytes, np.ndarray]:
    output = BytesIO()
    Image.fromarray(crop).save(output, "JPEG")
    jpeg = output.getvalue()
    return jpeg, decode_closeup(jpeg)
