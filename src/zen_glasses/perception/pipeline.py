"""Find taught items and track them across pictures. No storage or HTTP."""

from dataclasses import dataclass
from math import ceil, floor, isfinite
from threading import Lock

import numpy as np

from zen_glasses.perception.detect import Detector, square_crop
from zen_glasses.perception.matcher import ModelSlot, ObjectMatcher, TrainedBy
from zen_glasses.perception.tracker import Box, Tracker


class ModelNotReady(Exception):
    """The requested recognition model is unavailable."""


@dataclass(frozen=True)
class ItemDetection:
    track_id: int
    entity_id: int | None
    label: str | None
    confidence: float
    box: Box


@dataclass(frozen=True)
class FrameResult:
    items: list[ItemDetection]
    model_name: str
    trained_by: TrainedBy


@dataclass(frozen=True)
class TaughtItem:
    name: str
    kind: str


def _visible_box(box: Box, width: int, height: int) -> Box | None:
    if len(box) != 4 or not all(isfinite(value) for value in box):
        return None
    x1, y1, x2, y2 = box
    clipped = max(0, x1), max(0, y1), min(width, x2), min(height, y2)
    return clipped if clipped[0] < clipped[2] and clipped[1] < clipped[3] else None


def _crop(frame: np.ndarray, box: Box) -> np.ndarray:
    x1, y1, x2, y2 = box
    # Very small boxes can fall inside a single pixel. Include that pixel.
    if int(x1) == int(x2) or int(y1) == int(y2):
        box = floor(x1), floor(y1), ceil(x2), ceil(y2)
    return np.asarray(square_crop(frame, box))


class PerceptionPipeline:
    def __init__(self, detector: Detector | None, models: dict[ModelSlot, ObjectMatcher]):
        self.detector = detector
        self.models = models.copy()
        self.active_slot = "trained" if "trained" in models else "untrained" if models else None
        self._items: dict[int, TaughtItem] = {}
        self._prompts: list[str] = []
        self._tracker = Tracker()
        self._lock = Lock()

    def reset_tracks(self) -> None:
        with self._lock:
            self._tracker.reset()

    def set_object_model(self, name: ModelSlot) -> None:
        with self._lock:
            if name not in self.models:
                raise ModelNotReady
            if self.active_slot != name:
                self.active_slot = name
                self._tracker.clear_names()

    def add_item(self, entity_id: int, name: str, kind: str, crops: list[np.ndarray]) -> None:
        """Add RGB examples to every loaded model before exposing the new item."""
        with self._lock:
            if not crops or not self.models:
                raise ValueError("Teaching needs pictures and at least one object model.")
            examples = [
                (model.gallery, model.gallery.prepare_examples(model.embedder.embed(crops)))
                for model in self.models.values()
            ]
            for gallery, vectors in examples:
                gallery._append(entity_id, vectors)
            self._items[entity_id] = TaughtItem(name, kind)

    def process(self, frame: np.ndarray) -> FrameResult:
        """Process a BGR picture and return normalized boxes and confirmed names."""
        with self._lock:
            if self.detector is None or self.active_slot is None:
                raise ModelNotReady
            model = self.models[self.active_slot]
            items = self._recognize(frame, model) if self._items else []
            return FrameResult(items, model.name, model.trained_by)

    def _recognize(self, frame: np.ndarray, model: ObjectMatcher) -> list[ItemDetection]:
        by_kind: dict[str, set[int]] = {}
        for entity_id, item in self._items.items():
            by_kind.setdefault(item.kind, set()).add(entity_id)
        prompts = sorted(by_kind)
        if prompts != self._prompts:
            self.detector.set_prompts(prompts)
            self._prompts = prompts

        height, width = frame.shape[:2]
        boxes, eligible = [], []
        for detection in self.detector.detect(frame):
            box = _visible_box(detection["box"], width, height)
            kind = detection["prompt"]
            if box is not None and kind in by_kind:
                boxes.append(box)
                eligible.append(by_kind[kind])

        matches = []
        if boxes:
            fingerprints = model.embedder.embed([_crop(frame, box) for box in boxes])
            matches = [
                model.gallery.best_match(vector, ids)
                for vector, ids in zip(fingerprints, eligible, strict=True)
            ]
        candidates = [None] * len(matches)
        used = set()
        for index in sorted(range(len(matches)), key=lambda index: -matches[index][1]):
            entity_id, score = matches[index]
            if entity_id is not None and score >= model.threshold and entity_id not in used:
                candidates[index] = entity_id
                used.add(entity_id)

        tracks = self._tracker.update(boxes, candidates)
        return [
            ItemDetection(
                track_id,
                entity_id,
                self._items[entity_id].name if entity_id is not None else None,
                float(min(1, max(0, score))),
                (box[0] / width, box[1] / height, box[2] / width, box[3] / height),
            )
            for box, (_, score), (track_id, entity_id) in zip(boxes, matches, tracks, strict=True)
        ]
