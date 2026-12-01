"""Find faces with pretrained YuNet and make fingerprints with pretrained SFace."""

import logging
import os
import stat
from collections.abc import Callable, Iterator
from dataclasses import dataclass, field, replace
from hashlib import sha256
from math import ceil, floor, isfinite
from pathlib import Path
from threading import Event

import cv2
import numpy as np

from zen_glasses.perception.fingerprints import (
    FACE_DIM,
    FACE_EXAMPLES,
    fingerprint_bytes,
    read_face_fingerprint,
)
from zen_glasses.perception.gallery import Gallery
from zen_glasses.perception.teaching import MIN_SHARPNESS, MIN_SIDE, Capture, CaptureUpdate
from zen_glasses.perception.tracker import MAX_MISSED_FRAMES, MIN_OVERLAP, Box, Tracker, iou, visible_box

logger = logging.getLogger(__name__)
MAX_RECOGNIZED_FACES = 5
FACE_LOST = "I lost track of the face. Try again with just that person in view."
FACE_TIMEOUT = "I did not get 10 clear pictures of the face in time. Try again."
FACE_CHANGED = "The face changed while I was learning it. Try again with just that person in view."
FACE_MODEL_FAILURE = "I could not learn the face. Try again."
FACE_MODEL_FILES = {
    "YuNet": (
        "yunet/face_detection_yunet_2026may.onnx",
        229_738,
        "ebafce4e3c118d6554634be5c27ab333b4c047a9a8c3faf1d7cf93101c22f0f0",
    ),
    "SFace": (
        "sface/face_recognition_sface_2021dec.onnx",
        38_696_353,
        "0ba9fbfa01b5270c96627c4ef784da859931e02f04419c829e83484087c34e79",
    ),
}


def _checked_model(folder: Path, name: str) -> bytes:
    relative, size, expected_hash = FACE_MODEL_FILES[name]
    path = folder / relative
    try:
        if not stat.S_ISREG(path.lstat().st_mode):
            raise OSError
        # Check the open file too in case the directory entry changed.
        flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0)
        with os.fdopen(os.open(path, flags), "rb") as model:
            info = os.fstat(model.fileno())
            if not stat.S_ISREG(info.st_mode) or info.st_size != size:
                raise OSError
            data = bytearray()
            digest = sha256()
            while chunk := model.read(min(1024 * 1024, size + 1 - len(data))):
                data.extend(chunk)
                digest.update(chunk)
            if len(data) != size or digest.hexdigest() != expected_hash:
                raise OSError
            return bytes(data)
    except OSError:
        raise ValueError(f"{name} model could not be verified.") from None


@dataclass(frozen=True)
class Face:
    box: Box
    landmarks: tuple[tuple[float, float], ...]
    score: float


class FaceModels:
    def __init__(self, detector: cv2.FaceDetectorYN, recognizer: cv2.FaceRecognizerSF, model_key: str):
        self._detector = detector
        self._recognizer = recognizer
        self.model_key = model_key

    @classmethod
    def load(cls, folder: Path) -> "FaceModels":
        yunet = _checked_model(folder, "YuNet")
        sface = _checked_model(folder, "SFace")
        try:
            detector = cv2.FaceDetectorYN.create("onnx", yunet, b"", (320, 320))
        except cv2.error:
            raise ValueError("YuNet model could not be loaded.") from None
        try:
            recognizer = cv2.FaceRecognizerSF.create("onnx", sface, b"")
        except cv2.error:
            raise ValueError("SFace model could not be loaded.") from None
        return cls(detector, recognizer, FACE_MODEL_FILES["SFace"][2])

    def find(self, picture: np.ndarray) -> tuple[Face, ...]:
        height, width = picture.shape[:2]
        detection_width, detection_height = width, height
        longest = max(width, height)
        if longest > 640:
            detection_width = max(1, round(width * 640 / longest))
            detection_height = max(1, round(height * 640 / longest))
            picture = cv2.resize(picture, (detection_width, detection_height), interpolation=cv2.INTER_AREA)

        self._detector.setInputSize((detection_width, detection_height))
        result = self._detector.detect(picture)
        if not result:
            return ()
        found, rows = result
        if not found or not isinstance(rows, np.ndarray) or rows.ndim != 2 or rows.shape[1] != 15:
            return ()

        sx, sy = width / detection_width, height / detection_height
        faces = []
        for row in rows:
            if not np.isfinite(row).all():
                continue
            x, y, w, h, *landmarks, score = map(float, row)
            x1, y1 = max(0.0, x * sx), max(0.0, y * sy)
            x2, y2 = min(width, (x + w) * sx), min(height, (y + h) * sy)
            if x2 <= x1 or y2 <= y1:
                continue
            points = tuple((px * sx, py * sy) for px, py in zip(landmarks[::2], landmarks[1::2], strict=True))
            faces.append(Face((x1, y1, x2, y2), points, score))
        return tuple(faces)

    def fingerprint(self, picture: np.ndarray, face: Face) -> np.ndarray:
        x1, y1, x2, y2 = face.box
        points = [coordinate for point in face.landmarks for coordinate in point]
        row = np.array([x1, y1, x2 - x1, y2 - y1, *points, face.score], dtype=np.float32)
        aligned = self._recognizer.alignCrop(picture, row)
        vector = self._recognizer.feature(aligned)
        if not isinstance(vector, np.ndarray) or vector.shape != (1, FACE_DIM):
            raise ValueError("Wrong fingerprint shape.")
        return read_face_fingerprint(fingerprint_bytes(vector[0])).copy()


@dataclass(frozen=True)
class PersonDetection:
    track_id: int
    entity_id: int | None
    label: str | None
    confidence: float
    box: Box
    confirmed_since: float | None = None


class FaceCapture(Capture):
    def __init__(self, clock: Callable[[], float]):
        super().__init__(clock)
        self.connection: Event | None = None
        self._reference: Gallery | None = None

    def before_prompts(self) -> bool:
        left = self.seconds_left()
        return left is None or left > 0

    def after_prompts(self) -> None:
        # Faces use the deadline from registration because there are no detector words to load.
        pass

    def stopped(self) -> bool:
        return (
            self.cancelled.is_set()
            or self.complete.is_set()
            or (self.connection is not None and self.connection.is_set())
        )

    def clear_reference(self) -> None:
        self._reference = None

    def follow_face(self, boxes: list[Box], track_ids: list[int]) -> tuple[int | None, str | None]:
        if self.box is None:
            if not boxes:
                return None, None
            self.track_id, self.box = track_ids[0], boxes[0]

        if any(track_id != self.track_id for track_id in track_ids):
            self._alone = False
        chosen = next((index for index, track_id in enumerate(track_ids) if track_id == self.track_id), None)
        if chosen is None or iou(self.box, boxes[chosen]) < MIN_OVERLAP:
            self._missed += 1
            return None, FACE_LOST if self._missed > MAX_MISSED_FRAMES else None

        box = boxes[chosen]
        if any(iou(box, other) >= MIN_OVERLAP for index, other in enumerate(boxes) if index != chosen):
            return None, FACE_LOST
        if self._missed and not self._alone:
            # The tracker can reuse a track after a gap when another face was in view.
            return None, FACE_LOST
        self._missed = 0
        self.box = box
        return chosen, None

    def matches_first(self, blob: bytes, threshold: float) -> bool:
        vector = read_face_fingerprint(blob)
        if self._reference is None:
            reference = Gallery(FACE_DIM)
            reference.add(1, vector[None, :])
            self._reference = reference
            return True
        return self._reference.best_match(vector)[1] >= threshold


@dataclass(frozen=True)
class FaceCaptureUpdate(CaptureUpdate):
    capture: FaceCapture
    example: None = field(default=None, init=False)
    fingerprint: bytes | None = None


@dataclass(frozen=True)
class PreparedPerson:
    name: str
    names: dict[int, str]
    gallery: Gallery
    model_key: str

    def bind(self, entity_id: int) -> None:
        self.names[entity_id] = self.name
        self.gallery._entities[-FACE_EXAMPLES:] = entity_id


class FaceRecognition:
    """Live face state, used under the pipeline lock."""

    def __init__(self, models: FaceModels, threshold: float, track_ids: Iterator[int]):
        self.models = models
        self.threshold = threshold
        self.gallery = Gallery(FACE_DIM)
        self.names: dict[int, str] = {}
        self.tracker = Tracker(track_ids)
        self.latest: dict[int, Box] = {}
        self._reported_errors: set[tuple[str, str]] = set()

    def add_person(self, entity_id: int, name: str, vectors: list[np.ndarray]) -> bool:
        if entity_id in self.names:
            return False
        # Prepare the name first so failure cannot leave gallery rows without it.
        names = self.names.copy()
        names[entity_id] = name
        self.gallery.add(entity_id, np.asarray(vectors))
        self.names = names
        return True

    def prepare_person(self, name: str, vectors: list[np.ndarray]) -> PreparedPerson:
        if len(vectors) != FACE_EXAMPLES:
            raise ValueError(f"Teaching a person needs {FACE_EXAMPLES} fingerprints.")
        prepared = self.gallery.prepare_examples(np.asarray(vectors))
        gallery = Gallery(FACE_DIM)
        gallery._vectors, gallery._entities = self.gallery._with_examples(0, prepared)
        return PreparedPerson(name, self.names.copy(), gallery, self.models.model_key)

    def publish_person(self, prepared: PreparedPerson) -> None:
        self.names, self.gallery = prepared.names, prepared.gallery

    def reset_tracks(self) -> None:
        self.tracker.reset()
        self.latest.clear()

    def forget(self, entity_id: int | None) -> None:
        if entity_id is None:
            self.gallery.clear()
            self.names.clear()
        else:
            self.gallery.remove(entity_id)
            self.names.pop(entity_id, None)
        self.tracker.forget(entity_id)
        self.latest.clear()

    def _report_error(self, operation: str, error: Exception) -> None:
        error_type = type(error).__name__
        if (operation, error_type) not in self._reported_errors:
            self._reported_errors.add((operation, error_type))
            logger.error("Face %s failed: %s", operation, error_type)

    def recognize(
        self, picture: np.ndarray, arrived_at: float, capture: FaceCapture | None = None
    ) -> tuple[list[PersonDetection], FaceCaptureUpdate | None]:
        try:
            found = self.models.find(picture)
        except Exception as error:
            self._report_error("finding", error)
            found = ()

        height, width = picture.shape[:2]
        faces = []
        for face in found:
            box = visible_box(face.box, width, height)
            if box is not None and all(isfinite(value) for point in face.landmarks for value in point):
                faces.append(face if box == face.box else replace(face, box=box))
        faces.sort(key=lambda face: -(face.box[2] - face.box[0]) * (face.box[3] - face.box[1]))

        matches: list[tuple[int | None, float]] = [(None, 0.0)] * len(faces)
        fingerprints: dict[int, np.ndarray | None] = {}
        if self.names:
            for index, face in enumerate(faces[:MAX_RECOGNIZED_FACES]):
                fingerprints[index] = None  # Teaching must not retry a failed recognition fingerprint.
                try:
                    vector = self.models.fingerprint(picture, face)
                    fingerprints[index] = vector
                    matches[index] = self.gallery.best_match(vector)
                except Exception as error:
                    self._report_error("fingerprint", error)

        candidates = [None] * len(matches)
        used = set()
        for index in sorted(range(len(matches)), key=lambda index: -matches[index][1]):
            entity_id, score = matches[index]
            if entity_id is not None and score >= self.threshold and entity_id not in used:
                candidates[index] = entity_id
                used.add(entity_id)

        boxes = [face.box for face in faces]
        tracks = self.tracker.update(boxes, candidates, arrived_at=arrived_at)
        self.latest = {track_id: box for (track_id, _), box in zip(tracks, boxes, strict=True)}
        people = [
            PersonDetection(
                track_id,
                entity_id,
                self.names[entity_id] if entity_id is not None else None,
                float(min(1, max(0, score))) if entity_id is not None else 0.0,
                (x1 / width, y1 / height, x2 / width, y2 / height),
                self.tracker.confirmed_since(track_id),
            )
            for (track_id, entity_id), (_, score), (x1, y1, x2, y2) in zip(
                tracks, matches, boxes, strict=True
            )
        ]
        teaching = (
            self._collect(capture, picture, faces, list(self.latest), fingerprints)
            if capture is not None
            else None
        )
        return people, teaching

    def _collect(
        self,
        capture: FaceCapture,
        picture: np.ndarray,
        faces: list[Face],
        track_ids: list[int],
        fingerprints: dict[int, np.ndarray | None],
    ) -> FaceCaptureUpdate | None:
        if capture.stopped():
            return None
        if capture.seconds_left() <= 0:
            return FaceCaptureUpdate(capture, error=FACE_TIMEOUT)
        chosen, error = capture.follow_face([face.box for face in faces], track_ids)
        if error is not None:
            return FaceCaptureUpdate(capture, error=error)
        if chosen is None:
            return None
        face = faces[chosen]
        x1, y1, x2, y2 = face.box
        if min(x2 - x1, y2 - y1) < MIN_SIDE:
            return None
        try:
            crop = picture[floor(y1) : ceil(y2), floor(x1) : ceil(x2)]
            gray = cv2.cvtColor(crop, cv2.COLOR_BGR2GRAY)
            if cv2.Laplacian(gray, cv2.CV_64F).var() < MIN_SHARPNESS:
                return None
            vector = (
                fingerprints[chosen] if chosen in fingerprints else self.models.fingerprint(picture, face)
            )
            if vector is None:
                return FaceCaptureUpdate(capture, error=FACE_MODEL_FAILURE)
            if capture.stopped():
                return None
            if capture.seconds_left() <= 0:
                return FaceCaptureUpdate(capture, error=FACE_TIMEOUT)
            blob = fingerprint_bytes(vector)
            if not capture.matches_first(blob, self.threshold):
                return FaceCaptureUpdate(capture, error=FACE_CHANGED)
        except Exception as error:
            self._report_error("fingerprint", error)
            return FaceCaptureUpdate(capture, error=FACE_MODEL_FAILURE)
        if capture.stopped():
            return None
        if capture.seconds_left() <= 0:
            return FaceCaptureUpdate(capture, error=FACE_TIMEOUT)
        return FaceCaptureUpdate(capture, fingerprint=blob)
