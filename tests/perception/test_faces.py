from dataclasses import FrozenInstanceError
from hashlib import sha256
from types import SimpleNamespace

import numpy as np
import pytest

from zen_glasses.perception import faces
from zen_glasses.perception.fingerprints import fingerprint_bytes, read_face_fingerprint


@pytest.fixture
def model_files(tmp_path, monkeypatch):
    models = {}
    for name, (relative, _, _) in faces.FACE_MODEL_FILES.items():
        content = name.encode()
        path = tmp_path / relative
        path.parent.mkdir()
        path.write_bytes(content)
        models[name] = (relative, len(content), sha256(content).hexdigest())
    monkeypatch.setattr(faces, "FACE_MODEL_FILES", models)
    return tmp_path


@pytest.fixture
def factories(monkeypatch):
    calls = []

    class Detector:
        @staticmethod
        def create(*args):
            calls.append(("YuNet", args))
            return Detector()

    class Recognizer:
        @staticmethod
        def create(*args):
            calls.append(("SFace", args))
            return Recognizer()

    monkeypatch.setattr(faces.cv2, "FaceDetectorYN", Detector)
    monkeypatch.setattr(faces.cv2, "FaceRecognizerSF", Recognizer)
    return calls


def test_faces_learn_on_naming_loads_both_checked_buffers(model_files, factories, monkeypatch):
    create = faces.cv2.FaceDetectorYN.create

    def replace_sface_after_checks(*args):
        relative, _, _ = faces.FACE_MODEL_FILES["SFace"]
        (model_files / relative).write_bytes(b"changed")
        return create(*args)

    monkeypatch.setattr(faces.cv2.FaceDetectorYN, "create", replace_sface_after_checks)
    models = faces.FaceModels.load(model_files)
    assert factories == [
        ("YuNet", ("onnx", b"YuNet", b"", (320, 320))),
        ("SFace", ("onnx", b"SFace", b"")),
    ]
    assert models.model_key == sha256(b"SFace").hexdigest()


@pytest.mark.parametrize("name", ["YuNet", "SFace"])
@pytest.mark.parametrize("problem", ["missing", "symlink", "directory", "size", "hash"])
def test_faces_learn_on_naming_refuses_bad_files_before_opencv(model_files, factories, name, problem):
    relative, size, _ = faces.FACE_MODEL_FILES[name]
    path = model_files / relative
    if problem == "missing":
        path.unlink()
    elif problem == "symlink":
        target = path.rename(path.with_suffix(".other"))
        path.symlink_to(target)
    elif problem == "directory":
        path.unlink()
        path.mkdir()
    else:
        path.write_bytes(b"x" * (size + (problem == "size")))

    with pytest.raises(ValueError, match=name) as caught:
        faces.FaceModels.load(model_files)
    assert str(model_files) not in str(caught.value)
    assert not factories


@pytest.mark.parametrize("name", ["YuNet", "SFace"])
def test_faces_learn_on_naming_model_error_is_private(model_files, factories, monkeypatch, name):
    def unavailable(*_args):
        raise faces.cv2.error(str(model_files))

    factory = faces.cv2.FaceDetectorYN if name == "YuNet" else faces.cv2.FaceRecognizerSF
    monkeypatch.setattr(factory, "create", unavailable)
    with pytest.raises(ValueError, match=name) as caught:
        faces.FaceModels.load(model_files)
    assert str(model_files) not in str(caught.value)
    assert caught.value.__suppress_context__


ROW = [-2, 1, 6, 6, -1, 2, 2, 3, 3, 4, 4, 5, 5, 6, 0.75]


@pytest.mark.parametrize(
    ("original", "detection"),
    [
        ((1280, 720), (640, 360)),
        ((360, 1280), (180, 640)),
        ((1001, 777), (640, 497)),
        ((640, 300), (640, 300)),
        ((9, 4), (9, 4)),
    ],
)
def test_faces_name_if_sure_scales_boxes_and_landmarks(original, detection):
    calls = []
    picture = np.zeros((original[1], original[0], 3), dtype=np.uint8)

    def detect(image):
        assert image.shape == (detection[1], detection[0], 3)
        if original == detection:
            assert image is picture
        calls.append("detect")
        return 1, np.array([ROW], dtype=np.float32)

    detector = SimpleNamespace(setInputSize=calls.append, detect=detect)
    models = faces.FaceModels(detector, None, "key")
    for _ in range(2):
        (face,) = models.find(picture)
        sx, sy = original[0] / detection[0], original[1] / detection[1]
        assert face.box == (0, sy, 4 * sx, min(7 * sy, original[1]))
        assert face.landmarks == (
            (-sx, 2 * sy),
            (2 * sx, 3 * sy),
            (3 * sx, 4 * sy),
            (4 * sx, 5 * sy),
            (5 * sx, 6 * sy),
        )
        assert face.score == 0.75
        with pytest.raises(FrozenInstanceError):
            face.score = 1
    assert calls == [detection, "detect", detection, "detect"]


@pytest.mark.parametrize(
    "result",
    [
        None,
        False,
        (1, None),
        (1, [ROW]),
        (False, np.array([ROW])),
        (1, np.array(ROW)),
        (1, np.zeros((1, 14))),
        (1, np.zeros((1, 15, 1))),
        (1, np.empty((0, 15))),
    ],
)
def test_faces_name_if_sure_handles_empty_or_bad_detection_results(result):
    detector = SimpleNamespace(setInputSize=lambda _: None, detect=lambda _: result)
    models = faces.FaceModels(detector, None, "key")
    assert models.find(np.zeros((8, 8, 3), dtype=np.uint8)) == ()


def test_faces_name_if_sure_skips_invalid_rows_and_clips_to_picture():
    rows = np.array([ROW] * 7, dtype=np.float32)
    rows[0, 0] = np.nan
    rows[1, 4] = np.inf
    rows[2, 14] = np.nan
    rows[3, 2] = -1
    rows[4, :4] = (9, 0, 1, 1)
    rows[5, 3] = 0
    rows[6, :4] = (1, -1, 10, 10)
    detector = SimpleNamespace(setInputSize=lambda _: None, detect=lambda _: (1, rows))
    (face,) = faces.FaceModels(detector, None, "key").find(np.zeros((8, 8, 3), dtype=np.uint8))
    assert face.box == (1, 0, 8, 8)


def test_faces_learn_on_naming_uses_original_pixels_and_copies_reused_buffer():
    picture = np.zeros((800, 1280, 3), dtype=np.uint8)
    face = faces.Face((1, 2, 9, 12), ((-1, 3), (7, 3), (5, 5), (4, 7), (6, 7)), 0.75)
    aligned = object()
    buffer = np.zeros((1, 128), dtype=np.float32)

    def align_crop(image, row):
        assert image is picture
        np.testing.assert_array_equal(row, [1, 2, 8, 10, -1, 3, 7, 3, 5, 5, 4, 7, 6, 7, 0.75])
        assert row.dtype == np.float32
        return aligned

    def feature(image):
        assert image is aligned
        buffer[:] += 2
        return buffer

    models = faces.FaceModels(None, SimpleNamespace(alignCrop=align_crop, feature=feature), "key")
    first = models.fingerprint(picture, face)
    second = models.fingerprint(picture, face)
    assert first.shape == (128,) and first.dtype.str == "<f4" and first.flags.owndata
    assert (first == 2).all() and (second == 4).all()
    blob = fingerprint_bytes(first)
    assert len(blob) == 512 and blob[:4] == b"\x00\x00\x00@"
    np.testing.assert_array_equal(read_face_fingerprint(blob), first)


@pytest.mark.parametrize(
    "output",
    [
        None,
        np.ones((128, 1)),
        np.ones((1, 127)),
        np.zeros((1, 128)),
        np.full((1, 128), np.nan),
        np.full((1, 128), np.inf),
    ],
)
def test_faces_learn_on_naming_rejects_invalid_model_fingerprint(output):
    recognizer = SimpleNamespace(alignCrop=lambda *args: None, feature=lambda _: output)
    face = faces.Face((0, 0, 1, 1), ((0, 0),) * 5, 0.75)
    with pytest.raises(ValueError, match="fingerprint"):
        faces.FaceModels(None, recognizer, "key").fingerprint(np.zeros((1, 1, 3), dtype=np.uint8), face)


@pytest.mark.parametrize("vector", [np.ones((1, 128)), np.zeros(128), np.full(128, np.inf)])
def test_faces_learn_on_naming_rejects_bad_vectors_for_storage(vector):
    with pytest.raises(ValueError, match="fingerprint"):
        fingerprint_bytes(vector)
