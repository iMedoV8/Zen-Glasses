"""Find faces with pretrained YuNet and make fingerprints with pretrained SFace."""

import os
import stat
from dataclasses import dataclass
from hashlib import sha256
from pathlib import Path

import cv2
import numpy as np

from zen_glasses.perception.fingerprints import FACE_DIM, fingerprint_bytes, read_face_fingerprint
from zen_glasses.perception.tracker import Box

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
