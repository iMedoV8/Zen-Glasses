"""Follow one object and make examples in the picture thread."""

from collections import Counter
from collections.abc import Callable
from copy import copy
from dataclasses import dataclass
from io import BytesIO
from statistics import median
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
REFIND_MARGIN = 0.05
QUICK_RETURN_SECONDS = 0.6
DOT_GRACE_SECONDS = 1.5
DOT_FRAMES = 3
DOT_RADIUS = 0.12  # Fraction of the shorter side of the picture.
MIN_SIDE = 64
MIN_SHARPNESS = 15
SHARPNESS_WINDOW = 8
SHARPNESS_FRACTION = 0.5
MOTION_MIN_AXIS_ENERGY = 4
MOTION_AXIS_RATIO = 0.2
DUPLICATE_OVERLAP = 0.95  # Starting rule for almost identical boxes. It has not been measured.
IDLE_TIMEOUT = "I didn't get a new picture for 30 seconds. Try again."
MAX_TIMEOUT = "Teaching took too long. Try again."
MODEL_FAILURE = "I could not make examples for the item. Try again."
TeachingHint = Literal["too_small", "blurry", "same_view", "lost", "two_items", "preparing"]


class GlassesConnection(Event):
    def __init__(self, generation: int):
        super().__init__()
        self.generation = generation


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
        self.preparation_failed = Event()
        self._timing = Lock()
        self._deadline: float | None = None
        self._first = True
        self.kind: str
        self.track_id: int | None = None
        self.box: Box | None = None
        self._missed = 0  # Used by face capture.
        self._alone = True
        self.matcher_key: str | None = None
        self._requires_refind = False
        self._last_box_at: float | None = None
        self._misses = 0
        self._revision = 0
        self._pause_at: float | None = None
        self._paused_idle: float | None = None
        self._refind_track: int | None = None
        self._refind_streak = 0
        self._views: Gallery | None = None
        self._trusted: Gallery | None = None
        self._sharp_track: int | None = None
        self._sharpness: list[float] = []
        self._miss_reason: str | None = None
        self._streak_broken = False
        self._frame_times: list[float] = []
        self._started: float | None = None
        self._last_kept = 0.0
        self._longest_gap = 0.0
        self._seen = 0
        self._kept = 0
        self._skipped: Counter[str] = Counter()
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

    def frame_state(self) -> "Capture":
        with self._timing:
            return copy(self)

    def pause(self) -> float:
        with self._timing:
            now = self.clock()
            self._revision += 1
            self._pause_at = now
            self._paused_idle = None if self._deadline is None else max(0, self._deadline - now)
            self._deadline = None
            return max(0, self._started + MAX_SECONDS - now)

    def resume(self) -> None:
        with self._timing:
            now = self.clock()
            self._revision += 1
            self._requires_refind = self._views is not None
            self._refind_track, self._refind_streak = None, 0
            self._last_kept += now - self._pause_at
            if self._paused_idle is not None:
                self._deadline = now + self._paused_idle
            self._pause_at = None
            self._paused_idle = None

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

    def preparing(self) -> bool:
        with self._timing:
            return self._first and self._deadline is None and self._pause_at is None

    def before_prompts(self) -> bool:
        with self._timing:
            if self._item_expiry(self.clock()) is not None:
                return False
            if self._first:
                self._deadline = None  # Loading detector words does not use the idle window.
            return True

    def after_prompts(self) -> None:
        with self._timing:
            self._start_idle()

    def install_prepared(self, install: Callable[[], bool]) -> None:
        with self._timing:
            if not self.cancelled.is_set() and self._item_expiry(self.clock()) is None and install():
                self._start_idle()

    def _start_idle(self) -> None:
        if self._first:
            if self._pause_at is None:
                self._last_kept = self.clock()
                self._deadline = self._last_kept + IDLE_SECONDS
            else:
                self._paused_idle = IDLE_SECONDS
                self._last_kept = self._pause_at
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
                f"same_view={self._skipped['same_view']} two_items={self._skipped['two_items']} "
                f"no_box={self._skipped['no_box']} match_failed={self._skipped['match_failed']} "
                f"streak_broken={self._skipped['streak_broken']} preparing={self._skipped['preparing']} "
                f"longest_gap={gap:.1f}s took={now - started:.1f}s "
                f"median_frame_ms={median(self._frame_times or [0]):.1f} "
                f"max_frame_ms={max(self._frame_times, default=0):.1f}"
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
        identity: Callable[[int], tuple[float, float]],
    ) -> tuple[int | None, TeachingHint | None]:
        def distance(index: int) -> float:
            return _centre_distance_squared(boxes[index], width / 2, height / 2)

        now = self.clock()
        self._miss_reason = None
        self._streak_broken = False
        same_kind = [i for i, kind in enumerate(kinds) if kind == self.kind]
        if self.box is None:
            nearest = (
                min(same_kind, key=distance)
                if same_kind
                else self._dot_target(boxes, kinds, ids, width, height, left)
            )
            if nearest is None:
                self._miss_reason = "no_box"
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
        quick = self._last_box_at is None or (
            self._misses <= 1 and now - self._last_box_at <= QUICK_RETURN_SECONDS
        )
        unambiguous = not ambiguous and (self._misses == 0 or len(same_kind) == 1)
        if (
            tracked is not None
            and unambiguous
            and not self._requires_refind
            and (quick or self._views is None)
        ):
            self._track_box(ids[tracked], boxes[tracked], now)
            return tracked, None
        if self._views is None:
            self._miss_reason = None if ambiguous else "no_box"
            return None, "two_items" if ambiguous else "lost"

        self._misses += 1
        if ambiguous or same_kind or self._misses > 1:
            self._requires_refind = True
        radius_squared = (DOT_RADIUS * min(width, height)) ** 2
        nearby = sorted(
            (i for i in same_kind if i in overlapping or distance(i) <= radius_squared), key=distance
        )
        candidates = []
        for index in nearby:
            if all(iou(boxes[index], boxes[other]) < DUPLICATE_OVERLAP for other in candidates):
                candidates.append(index)
                if len(candidates) == 3:
                    break
        scores = sorted(((identity(i), i) for i in candidates[:2]), reverse=True)
        if len(candidates) > 2:
            self._miss_reason = "match_failed"
            self._break_streak()
            return None, "two_items"
        if not scores:
            self._miss_reason = "no_box"
            self._break_streak()
            return None, "lost"
        (best, trusted), index = scores[0]
        if best < REFIND_SIMILARITY or trusted < REFIND_SIMILARITY:
            self._miss_reason = "match_failed"
            self._break_streak()
            return None, "lost"
        if len(scores) > 1 and best - scores[1][0][0] < REFIND_MARGIN:
            self._miss_reason = "match_failed"
            self._break_streak()
            return None, "two_items"

        track = ids[index]
        if track != self._refind_track:
            self._break_streak()
        self._refind_track = track
        self._refind_streak += 1
        if self._refind_streak < REFIND_PICTURES:
            return None, "lost"
        self._requires_refind = False
        self._refind_track, self._refind_streak = None, 0
        self._track_box(track, boxes[index], now)
        return index, None

    def _track_box(self, track: int, box: Box, now: float) -> None:
        self.track_id, self.box = track, box
        self._last_box_at = now
        self._misses = 0

    def _break_streak(self) -> None:
        self._streak_broken = self._refind_streak > 0
        self._refind_track, self._refind_streak = None, 0

    def sharp(self, crop: np.ndarray, track: int) -> bool:
        gray = cv2.cvtColor(crop, cv2.COLOR_RGB2GRAY)
        score = float(cv2.Laplacian(gray, cv2.CV_64F).var())
        if self._sharp_track != track:
            self._sharp_track, self._sharpness = track, []
        self._sharpness = (self._sharpness + [score])[-SHARPNESS_WINDOW:]
        if score < max(MIN_SHARPNESS, SHARPNESS_FRACTION * max(self._sharpness)):
            return False
        # A straight, sharp edge can have no energy in one direction. Motion blur
        # leaves some energy there, but far less than in the other direction.
        x = cv2.Sobel(gray, cv2.CV_64F, 1, 0, ksize=1)
        y = cv2.Sobel(gray, cv2.CV_64F, 0, 1, ksize=1)
        weak, strong = sorted((float((x * x).mean()), float((y * y).mean())))
        return not MOTION_MIN_AXIS_ENERGY <= weak < MOTION_AXIS_RATIO * strong

    def similarity(self, vector: np.ndarray) -> float:
        return self._views.best_match(vector)[1] if self._views is not None else 0.0

    def identity(self, vector: np.ndarray) -> tuple[float, float]:
        trusted = self._trusted.best_match(vector)[1] if self._trusted is not None else 0.0
        return self.similarity(vector), trusted

    def record(self, update: "CaptureUpdate") -> "CaptureUpdate | None":
        with self._timing:
            if (
                self.cancelled.is_set()
                or self._pause_at is not None
                or (update.connection is not None and update.connection.is_set())
                or (update.revision is not None and update.revision != self._revision)
            ):
                return None
            self._revision += 1
            now = self.clock()
            self._seen += 1
            self._frame_times.append(update.frame_ms)
            if (expired := self._item_expiry(now)) is not None:
                return CaptureUpdate(self, error=expired)
            if update.hint is not None and update.hint != "lost":
                self._skipped[update.hint] += 1
            if update.following is not None:
                work = update.following
                self.kind, self.track_id, self.box = work.kind, work.track_id, work.box
                self._last_box_at, self._misses = work._last_box_at, work._misses
                self._requires_refind = work._requires_refind
                self._refind_track, self._refind_streak = work._refind_track, work._refind_streak
                self._dot_track, self._dot_streak = work._dot_track, work._dot_streak
                self._sharp_track, self._sharpness = work._sharp_track, work._sharpness
                if work._miss_reason is not None:
                    self._skipped[work._miss_reason] += 1
                if work._streak_broken:
                    self._skipped["streak_broken"] += 1
            if (vector := update.vector) is not None:
                if self._views is None:
                    self._views = Gallery(len(vector))
                    self._trusted = Gallery(len(vector))
                self._views.add(1, vector[None])
                if self._kept < 2:
                    self._trusted.add(1, vector[None])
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
    following: Capture | None = None
    vector: np.ndarray | None = None
    revision: int | None = None
    connection: GlassesConnection | None = None
    frame_ms: float = 0


def make_closeup(crop: np.ndarray) -> tuple[bytes, np.ndarray]:
    output = BytesIO()
    Image.fromarray(crop).save(output, "JPEG")
    jpeg = output.getvalue()
    return jpeg, decode_closeup(jpeg)
