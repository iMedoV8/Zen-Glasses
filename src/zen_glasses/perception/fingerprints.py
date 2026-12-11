"""Read and write saved fingerprints without loading model libraries."""

import numpy as np

FACE_DIM = 128
FACE_EXAMPLES = 10


def read_fingerprint(blob: bytes, dim: int) -> np.ndarray:
    if not isinstance(blob, bytes) or len(blob) != dim * 4:
        raise ValueError("Wrong fingerprint length.")
    vector = np.frombuffer(blob, dtype="<f4")
    if not np.isfinite(vector).all() or not vector.any():
        raise ValueError("Invalid fingerprint.")
    return vector


def read_face_fingerprint(blob: bytes) -> np.ndarray:
    return read_fingerprint(blob, FACE_DIM)


def fingerprint_bytes(vector: np.ndarray) -> bytes:
    vector = np.asarray(vector, dtype="<f4")
    if vector.shape != (FACE_DIM,):
        raise ValueError("Wrong fingerprint shape.")
    blob = vector.tobytes()
    read_face_fingerprint(blob)
    return blob
