"""Find items and faces and track them across pictures. No storage or HTTP."""

import logging
from collections.abc import Iterable
from dataclasses import dataclass, field, replace
from itertools import count
from math import ceil, floor, isfinite
from threading import Event, Lock, Thread
from time import monotonic

import numpy as np

from zen_glasses.perception.detect import Detector, square_crop
from zen_glasses.perception.faces import (
    FaceCapture,
    FaceModels,
    FaceRecognition,
    PersonDetection,
    PreparedPerson,
)
from zen_glasses.perception.fingerprints import read_fingerprint
from zen_glasses.perception.gallery import Gallery
from zen_glasses.perception.matcher import ModelSlot, ObjectMatcher, TrainedBy
from zen_glasses.perception.teaching import (
    DUPLICATE_OVERLAP,
    MIN_SIDE,
    MODEL_FAILURE,
    SAME_VIEW_SIMILARITY,
    Capture,
    CaptureUpdate,
    GlassesConnection,
    make_closeup,
    make_fingerprint,
)
from zen_glasses.perception.tracker import Box, Tracker, iou, visible_box

logger = logging.getLogger(__name__)


class ModelNotReady(Exception):
    """The requested recognition model is unavailable."""


@dataclass(frozen=True)
class ItemDetection:
    track_id: int
    entity_id: int | None
    label: str | None
    confidence: float
    box: Box
    confirmed_since: float | None = None
    kind: str = ""
    everyday: bool = False


@dataclass(frozen=True)
class FrameResult:
    items: list[ItemDetection]
    model_name: str
    trained_by: TrainedBy
    teaching: CaptureUpdate | None = None
    people: list[PersonDetection] = field(default_factory=list)


@dataclass(frozen=True)
class TaughtItem:
    name: str
    kind: str


@dataclass(frozen=True)
class PreparedItem:
    item: TaughtItem
    items: dict[int, TaughtItem]
    galleries: list[tuple[Gallery, np.ndarray, np.ndarray, int]]

    def bind(self, entity_id: int) -> None:
        """Fill the private buffers once SQLite has assigned the ID, before commit."""
        self.items[entity_id] = self.item
        for _, _, entities, added in self.galleries:
            entities[-added:] = entity_id


def _crop(frame: np.ndarray, box: Box) -> np.ndarray:
    x1, y1, x2, y2 = box
    # Very small boxes can fall inside a single pixel. Include that pixel.
    if int(x1) == int(x2) or int(y1) == int(y2):
        box = floor(x1), floor(y1), ceil(x2), ceil(y2)
    return np.asarray(square_crop(frame, box))


class PerceptionPipeline:
    def __init__(
        self,
        detector: Detector | None,
        models: dict[ModelSlot, ObjectMatcher],
        *,
        everyday_kinds: Iterable[str] = (),
        everyday_min_confidence: float = 0.3,
        match_top_k: int = 1,
        match_margin: float = 0.0,
    ):
        if type(match_top_k) is not int or match_top_k < 1:
            raise ValueError("match_top_k must be a positive integer.")
        if type(match_margin) not in (int, float) or not isfinite(match_margin) or not 0 <= match_margin < 1:
            raise ValueError("match_margin must be a finite number in [0, 1).")
        self.detector = detector
        self.models = models.copy()
        self.active_slot = "trained" if "trained" in models else "untrained" if models else None
        self._everyday_kinds = frozenset(everyday_kinds)
        self._everyday_min_confidence = everyday_min_confidence
        self._match_top_k = match_top_k
        self._match_margin = float(match_margin)
        self._items: dict[int, TaughtItem] = {}
        self._encoded_detector = isinstance(detector, Detector)
        self._prompts: list[str] | None = detector.prompts if self._encoded_detector else []
        self._prompt_request: tuple[list[str], Capture | None] | None = None
        self._prompt_thread = False
        self._prompt_failure: list[str] | None = None
        self._track_ids = count(1)
        self._tracker = Tracker(self._track_ids)
        self.faces: FaceRecognition | None = None
        self._lock = Lock()
        self._track_connection: Event | None = None
        self._latest: dict[int, tuple[str, Box]] = {}
        self._capture: Capture | None = None

    def enable_faces(self, models: FaceModels, threshold: float) -> None:
        with self._lock:
            self.faces = FaceRecognition(models, threshold, self._track_ids)

    def add_person(self, entity_id: int, name: str, vectors: list[np.ndarray]) -> bool:
        with self._lock:
            if self.faces is None:
                raise ModelNotReady
            return self.faces.add_person(entity_id, name, vectors)

    def reset_tracks(self, connection: Event | None = None) -> None:
        with self._lock:
            self._track_connection = connection
            self._latest.clear()
            self._tracker.reset()
            if self.faces is not None:
                self.faces.reset_tracks()

    def set_object_model(self, name: ModelSlot) -> None:
        with self._lock:
            if name not in self.models:
                raise ModelNotReady
            if self.active_slot != name:
                self.active_slot = name
                self._tracker.clear_names()

    def forget(self, entity_id: int | None) -> None:
        with self._lock:
            if entity_id is None:
                for model in self.models.values():
                    model.gallery.clear()
                self._items.clear()
            else:
                for model in self.models.values():
                    model.gallery.remove(entity_id)
                self._items.pop(entity_id, None)
            self._tracker.forget(entity_id)
            self._latest.clear()
            if self.faces is not None:
                self.faces.forget(entity_id)

    def refresh_prompts(self) -> None:
        with self._lock:
            if self.detector is None:
                return
            capture = self._active_capture()
            if isinstance(capture, FaceCapture):
                capture = None
            try:
                self._request_prompts(self._wanted_prompts(capture), capture)
            except Exception as exc:
                logger.error("Detector prompt refresh failed: %s", type(exc).__name__)

    def _wanted_prompts(self, capture: Capture | None = None) -> list[str]:
        return self._prompt_words(
            (item.kind for item in self._items.values()), capture.kind if capture is not None else None
        )

    def _request_prompts(
        self, words: list[str], capture: Capture | None = None, *, cached_only: bool = False
    ) -> None:
        if not self._encoded_detector:
            self._set_prompts(words)
            return
        if self.detector.install_prompts(words):
            self._prompts = words
            self._prompt_request = None
            self._prompt_failure = None
        elif not cached_only and words != self._prompt_failure:
            request = (words, capture)
            if request != self._prompt_request:
                self._prompt_request = request
            if not self._prompt_thread:
                self._prompt_thread = True
                Thread(target=self._encode_prompts, name="detector-words", daemon=True).start()
        elif cached_only:
            self._prompt_request = None
            self._prompt_failure = None

    def _encode_prompts(self) -> None:
        while True:
            with self._lock:
                request = self._prompt_request
                if request is None:
                    self._prompt_thread = False
                    return
            words, capture = request
            try:
                prepared = self.detector.prepare_prompts(words)
                with self._lock:
                    if request is not self._prompt_request:
                        continue
                    if words != self._wanted_prompts(capture):
                        self._prompt_request = None
                        continue

                    def install(words=words, prepared=prepared) -> bool:
                        if self.detector.install_prompts(words, prepared):
                            self._prompts = words
                            return True
                        return False

                    if capture is None:
                        install()
                    elif capture is self._capture:
                        capture.install_prepared(install)
                    self._prompt_request = None
            except Exception as exc:
                logger.error("Detector word encoding failed: %s", type(exc).__name__)
                with self._lock:
                    if request is self._prompt_request:
                        self._prompt_failure = words
                        self._prompt_request = None
                        if capture is not None and capture.kind not in self._prompts:
                            capture.preparation_failed.set()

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

    def models_by_key(self) -> dict[str, ObjectMatcher]:
        models = {}
        for model in self.models.values():
            if model.model_key:
                models.setdefault(model.model_key, model)
        return models

    def prepare_item(self, name: str, kind: str, vectors: dict[str, np.ndarray]) -> PreparedItem:
        with self._lock:
            galleries = []
            for model in self.models.values():
                if model.model_key and model.model_key in vectors:
                    gallery = model.gallery
                    prepared = gallery.prepare_examples(vectors[model.model_key])
                    combined, entities = gallery._with_examples(0, prepared)
                    galleries.append((gallery, combined, entities, len(prepared)))
            if not galleries:
                raise ValueError("An item needs examples for a verified model.")
            return PreparedItem(TaughtItem(name, kind), self._items.copy(), galleries)

    def publish_item(self, prepared: PreparedItem) -> None:
        with self._lock:
            for gallery, vectors, entities, _ in prepared.galleries:
                gallery._vectors, gallery._entities = vectors, entities
            self._items = prepared.items

    def prepare_person(self, name: str, vectors: list[np.ndarray]) -> PreparedPerson:
        with self._lock:
            if self.faces is None:
                raise ModelNotReady
            return self.faces.prepare_person(name, vectors)

    def publish_person(self, prepared: PreparedPerson) -> None:
        with self._lock:
            self.faces.publish_person(prepared)

    def start_capture(
        self, capture: Capture, connection: Event | None, kind: str | None, track_id: int | None
    ) -> None:
        with self._lock:
            if capture.cancelled.is_set() or (
                connection is not None and connection.is_set() and track_id is not None
            ):
                raise ValueError("The headset disconnected. Try again.")
            if track_id is not None:
                track = self._latest.get(track_id)
                if connection is None or connection is not self._track_connection or track is None:
                    raise ValueError("Choose a track from the latest picture on the connected headset.")
                tracked_kind, capture.box = track
                if kind is not None and kind != tracked_kind:
                    raise ValueError("The kind must match the selected box.")
                capture.track_id = track_id
                kind = tracked_kind
            if kind is None:
                raise ValueError("Enter a kind for the item.")
            capture.kind = kind
            capture.matcher_key = self.models[self.active_slot].model_key
            capture.registered_item()
            self._capture = capture
            if self._encoded_detector:
                self._prompt_failure = None
                self._request_prompts(self._wanted_prompts(capture), capture)
                if kind not in self._prompts:
                    capture.before_prompts()

    def start_face_capture(
        self, capture: FaceCapture, connection: Event | None, track_id: int | None
    ) -> None:
        with self._lock:
            if self.faces is None or self.detector is None or self.active_slot not in self.models:
                raise ModelNotReady
            if capture.cancelled.is_set() or (connection is not None and connection.is_set()):
                raise ValueError("The headset disconnected. Try again.")
            if track_id is not None:
                box = self.faces.latest.get(track_id)
                if connection is None or connection is not self._track_connection or box is None:
                    raise ValueError("Choose a track from the latest picture on the connected headset.")
                capture.track_id, capture.box = track_id, box
            capture.connection = connection
            capture.registered()
            self._capture = capture

    def clear_capture(self, capture: Capture, *, refresh: bool = True) -> None:
        with self._lock:
            if isinstance(capture, FaceCapture):
                capture.clear_reference()
            if self._capture is capture:
                self._capture = None
                if refresh and not isinstance(capture, FaceCapture):
                    self._request_prompts(self._wanted_prompts(), cached_only=True)

    def _active_capture(self) -> Capture | None:
        capture = self._capture
        if capture is not None and (
            capture.cancelled.is_set()
            or (self._track_connection is not None and self._track_connection.is_set())
        ):
            return None
        return capture

    def process(self, frame: np.ndarray, *, arrived_at: float | None = None) -> FrameResult:
        """Process a BGR picture and return normalized boxes and confirmed names."""
        started_at = monotonic()
        if arrived_at is None:
            arrived_at = started_at
        with self._lock:
            if self.detector is None or self.active_slot is None:
                raise ModelNotReady
            model = self.models[self.active_slot]
            capture = self._active_capture()
            face_capture = capture if isinstance(capture, FaceCapture) else None
            item_capture = capture if face_capture is None else None
            connection = self._track_connection
            collecting = item_capture is not None and not item_capture.complete.is_set()
            words = self._wanted_prompts(item_capture)
            update = None
            if collecting and not item_capture.before_prompts():
                update = CaptureUpdate(item_capture, error=item_capture.timeout_message())
            self._request_prompts(
                words if update is None else self._wanted_prompts(),
                item_capture if update is None else None,
                cached_only=update is not None,
            )
            if collecting and update is None:
                if words == self._prompt_failure and item_capture.kind not in self._prompts:
                    update = CaptureUpdate(item_capture, error=MODEL_FAILURE)
                elif item_capture.kind not in self._prompts:
                    update = CaptureUpdate(item_capture, hint="preparing")
                else:
                    item_capture.after_prompts()
            usable = item_capture if update is None else None
            items, teaching = self._recognize(frame, model, usable, arrived_at)
            teaching = update or teaching
            people = []
            if self.faces is not None:
                people, face_teaching = self.faces.recognize(frame, arrived_at, face_capture)
                if face_capture is not None:
                    teaching = face_teaching
            if teaching is not None and item_capture is not None:
                teaching = replace(teaching, frame_ms=(monotonic() - started_at) * 1000)
                if isinstance(connection, GlassesConnection):
                    teaching = replace(teaching, connection=connection)
                else:
                    teaching = item_capture.record(teaching)
                    if teaching is not None and teaching.previous_kind is not None:
                        self._request_prompts(self._wanted_prompts(item_capture), item_capture)
        return FrameResult(items, model.name, model.trained_by, teaching, people)

    def _prompt_words(self, taught_kinds: Iterable[str], capture_kind: str | None = None) -> list[str]:
        words = set(taught_kinds) | self._everyday_kinds
        if capture_kind is not None:
            words.add(capture_kind)
        return sorted(words)

    def _set_prompts(self, prompts: list[str]) -> None:
        if prompts != self._prompts:
            self._prompts = None  # Retry if the model fails while changing its words.
            self.detector.set_prompts(prompts)
            self._prompts = prompts

    def _recognize(
        self, frame: np.ndarray, model: ObjectMatcher, capture: Capture | None, arrived_at: float
    ) -> tuple[list[ItemDetection], CaptureUpdate | None]:
        by_kind: dict[str, set[int]] = {}
        for entity_id, item in self._items.items():
            by_kind.setdefault(item.kind, set()).add(entity_id)
        capture_kind = capture.kind if capture is not None else None
        prompts = self._prompt_words(by_kind, capture_kind)
        if not self._prompts and capture is None:
            self._latest.clear()
            self._tracker.update([], [], arrived_at=arrived_at)
            return [], None

        height, width = frame.shape[:2]
        visible: list[tuple[Box, str, float | None]] = []
        for detection in self.detector.detect(frame) if self._prompts else ():
            box = visible_box(detection["box"], width, height)
            kind = detection["prompt"]
            if box is None or kind not in self._prompts or kind not in prompts:
                continue
            everyday_score = detection["conf"] if kind not in by_kind and kind != capture_kind else None
            if everyday_score is None or everyday_score >= self._everyday_min_confidence:
                visible.append((box, kind, everyday_score))

        if capture is not None and not capture.complete.is_set():
            # The detector can give the same physical box two words. Prefer the teaching word
            # only when the two boxes are almost identical, before assigning track IDs.
            target_boxes = [box for box, kind, _ in visible if kind == capture_kind]
            visible = [
                (box, kind, everyday_score)
                for box, kind, everyday_score in visible
                if kind == capture_kind
                or all(iou(box, target) < DUPLICATE_OVERLAP for target in target_boxes)
            ]

        boxes = [box for box, _, _ in visible]
        kinds = [kind for _, kind, _ in visible]
        matches = [(None, 0.0)] * len(boxes)
        recognizable = [i for i, kind in enumerate(kinds) if kind in by_kind]
        if recognizable:
            fingerprints = model.embedder.embed([_crop(frame, boxes[i]) for i in recognizable])
            for i, vector in zip(recognizable, fingerprints, strict=True):
                matches[i] = model.gallery.best_match(vector, by_kind[kinds[i]], top_k=self._match_top_k)
        by_entity: dict[int, list[tuple[float, int]]] = {}
        for index, (entity_id, score) in enumerate(matches):
            if entity_id is not None:
                by_entity.setdefault(entity_id, []).append((score, index))
        candidates = [None] * len(matches)
        for entity_id, entries in by_entity.items():
            entries.sort(key=lambda entry: (-entry[0], entry[1]))
            best_score, best_index = entries[0]
            if best_score < model.threshold:
                continue
            if (
                len(entries) > 1
                and self._match_margin > 0
                and best_score - entries[1][0] < self._match_margin
            ):
                continue
            candidates[best_index] = entity_id

        tracks = self._tracker.update(boxes, candidates, arrived_at=arrived_at)
        ids = [track for track, _ in tracks]
        self._latest = dict(zip(ids, zip(kinds, boxes, strict=True), strict=True))
        items = [
            ItemDetection(
                track_id,
                entity_id,
                self._items[entity_id].name if entity_id is not None else None,
                everyday_score if everyday_score is not None else float(min(1, max(0, score))),
                (box[0] / width, box[1] / height, box[2] / width, box[3] / height),
                self._tracker.confirmed_since(track_id),
                kind=kind,
                everyday=everyday_score is not None,
            )
            for (box, kind, everyday_score), (_, score), (track_id, entity_id) in zip(
                visible, matches, tracks, strict=True
            )
        ]
        return items, self._collect(capture, frame, boxes, kinds, ids, width, height)

    def _collect(self, capture, frame, boxes, kinds, ids, width, height) -> CaptureUpdate | None:
        if capture is None or capture.complete.is_set() or capture.cancelled.is_set():
            return None
        left = capture.seconds_left()
        if left <= 0:
            return CaptureUpdate(capture, error=capture.timeout_message())
        work = capture.frame_state()
        kind = work.kind
        models = self.models_by_key()
        crops: dict[int, np.ndarray] = {}
        closeups: dict[int, tuple[bytes, np.ndarray, dict[str, tuple[str, bytes]], np.ndarray]] = {}

        def crop(index: int) -> np.ndarray:
            if index not in crops:
                crops[index] = _crop(frame, boxes[index])
            return crops[index]

        def fingerprint(index: int) -> tuple[bytes, np.ndarray, dict[str, tuple[str, bytes]], np.ndarray]:
            if index not in closeups:
                jpeg, rgb = make_closeup(crop(index))
                # Use one stable model for comparing views even if the live model is switched.
                key = work.matcher_key
                model = models[key]
                blob = make_fingerprint(model, rgb)
                vector = read_fingerprint(blob, model.gallery.dim)
                closeups[index] = jpeg, rgb, {key: (model.name, blob)}, vector
            return closeups[index]

        vector = None
        try:
            index, hint = work.follow(
                boxes,
                kinds,
                ids,
                width,
                height,
                left,
                lambda candidate: work.identity(fingerprint(candidate)[3]),
            )
            if index is None:
                update = CaptureUpdate(capture, hint=hint)
            else:
                x1, y1, x2, y2 = boxes[index]
                if min(x2 - x1, y2 - y1) < MIN_SIDE:
                    update = CaptureUpdate(capture, hint="too_small")
                elif not work.sharp(np.asarray(square_crop(frame, boxes[index], out_size=None)), ids[index]):
                    update = CaptureUpdate(capture, hint="blurry")
                else:
                    jpeg, rgb, fingerprints, candidate = fingerprint(index)
                    if work.similarity(candidate) >= SAME_VIEW_SIMILARITY:
                        update = CaptureUpdate(capture, hint="same_view")
                    else:
                        for key, model in models.items():
                            if key not in fingerprints:
                                fingerprints[key] = (model.name, make_fingerprint(model, rgb))
                        update = CaptureUpdate(capture, (jpeg, fingerprints))
                        vector = candidate
        except Exception:
            update = CaptureUpdate(capture, error=MODEL_FAILURE)
        return replace(
            update,
            previous_kind=kind if work.kind != kind else None,
            following=work,
            vector=vector,
            revision=work._revision,
        )
