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


@pytest.fixture
def face_recognition(teaching_pipeline, monkeypatch):
    pipeline, _ = teaching_pipeline
    models = SimpleNamespace(model_key="face-key")
    detections = []
    find_calls = []
    fingerprint_calls = []
    vectors = {}

    def find(picture):
        assert pipeline._lock.locked()
        find_calls.append(picture)
        return tuple(detections)

    def fingerprint(picture, face):
        assert pipeline._lock.locked()
        assert picture is find_calls[-1]
        fingerprint_calls.append(face.landmarks[0][0])
        vector = vectors[face.landmarks[0][0]]
        if isinstance(vector, BaseException):
            raise vector
        return vector

    monkeypatch.setattr(models, "find", find, raising=False)
    monkeypatch.setattr(models, "fingerprint", fingerprint, raising=False)
    pipeline.enable_faces(models, 0.363)
    return pipeline, detections, vectors, find_calls, fingerprint_calls


def _face(box, index):
    return faces.Face(box, ((index, 1),) * 5, 0.9)


def _unknown(person):
    assert (person.entity_id, person.label, person.confidence, person.confirmed_since) == (
        None,
        None,
        0,
        None,
    )


def test_faces_name_if_sure_includes_exact_cutoff_and_restarts_on_a_gap_or_change(
    face_recognition, monkeypatch
):
    pipeline, detections, vectors, find_calls, _ = face_recognition
    picture = np.zeros((10, 20, 3), dtype=np.uint8)
    detections.append(_face((1, 1, 9, 9), 0))
    first_vector, second_vector = np.eye(128)[:2]
    vectors[0] = first_vector
    pipeline.add_person(10, "First", [first_vector])
    pipeline.add_person(20, "Second", [second_vector])
    match = [(10, np.nextafter(0.363, 0.0))]
    monkeypatch.setattr(pipeline.faces.gallery, "best_match", lambda _: match[0])

    def picture_at(time):
        result = pipeline.process(picture, arrived_at=time)
        assert result.items == []
        return result.people[0]

    for time in (1, 2, 3):
        _unknown(picture_at(time))
    match[0] = (10, 0.363)
    _unknown(picture_at(4))
    _unknown(picture_at(5))
    confirmed = picture_at(6)
    assert (confirmed.entity_id, confirmed.label, confirmed.confidence, confirmed.confirmed_since) == (
        10,
        "First",
        0.363,
        4,
    )
    assert confirmed.box == (0.05, 0.1, 0.45, 0.9)
    with pytest.raises(FrozenInstanceError):
        confirmed.label = "Different"

    face = detections.pop()
    assert pipeline.process(picture, arrived_at=7).people == []
    detections.append(face)
    _unknown(picture_at(8))
    _unknown(picture_at(9))
    again = picture_at(10)
    assert (again.track_id, again.confirmed_since) == (confirmed.track_id, 8)

    match[0] = (20, 1.00000001)
    _unknown(picture_at(11))
    _unknown(picture_at(12))
    new = picture_at(13)
    assert (new.track_id, new.label, new.confidence, new.confirmed_since) == (
        confirmed.track_id,
        "Second",
        1,
        11,
    )
    match[0] = (20, np.nextafter(0.363, 0.0))
    _unknown(picture_at(14))
    assert len(find_calls) == 14


def test_faces_name_if_sure_two_people_tie_and_only_the_better_face_can_match(face_recognition):
    pipeline, detections, vectors, _, _ = face_recognition
    picture = np.zeros((20, 30, 3), dtype=np.uint8)
    detections.extend([_face((0, 0, 12, 12), 0), _face((14, 0, 24, 10), 1)])
    first, second, other = np.eye(128)[:3]
    vectors.update({0: first + second, 1: first + 0.1 * other})
    pipeline.add_person(10, "First", [first])
    pipeline.add_person(20, "Second", [second])
    for _ in range(3):
        tied, better = pipeline.process(picture).people
    _unknown(tied)
    assert better.entity_id == 10

    vectors[0] = first + 0.5 * other
    weaker, winner = pipeline.process(picture).people
    _unknown(weaker)
    assert winner == better

    vectors[0] = first
    for _ in range(3):
        better_now, previous = pipeline.process(picture).people
    assert (better_now.track_id, better_now.entity_id) == (tied.track_id, 10)
    _unknown(previous)


def test_faces_strangers_unknown_track_every_face_but_only_fingerprint_the_largest_five(face_recognition):
    pipeline, detections, vectors, find_calls, calls = face_recognition
    picture = np.zeros((20, 70, 3), dtype=np.uint8)
    detections.extend(
        [
            _face((0, 0, 3, 3), 0),
            _face((5, 0, 10, 5), 1),
            _face((13, 0, 18, 5), 2),
            _face((21, 0, 24, 4), 3),
            _face((27, 0, 35, 7), 4),
            _face((39, 0, 43, 4), 5),
        ]
    )
    first = pipeline.process(picture).people
    assert len(first) == 6 and len(find_calls) == 1 and calls == []
    for person in first:
        _unknown(person)

    taught, stranger = np.eye(128)[:2]
    vectors.update({index: stranger for index in range(6)})
    vectors[0] = taught
    pipeline.add_person(10, "Only taught face", [taught])
    for _ in range(3):
        people = pipeline.process(picture).people
    assert calls == [4, 1, 2, 5, 3] * 3
    assert [person.track_id for person in people] == [person.track_id for person in first]
    for person in people:
        _unknown(person)

    detections[0] = _face((0, 0, 4, 4), 0)
    for _ in range(3):
        people = pipeline.process(picture).people
    assert calls[-5:] == [4, 1, 2, 0, 5]
    assert people[3].track_id == first[-1].track_id and people[3].entity_id == 10


def test_faces_strangers_unknown_skip_bad_boxes_and_landmarks(face_recognition):
    pipeline, detections, _, _, _ = face_recognition
    detections.extend(
        [
            _face((np.nan, 0, 5, 5), 0),
            _face((11, 0, 20, 5), 1),
            _face((5, 5, 5, 10), 2),
            _face((0, 0, 5, 5), np.inf),
            _face((-2, 6, 7, 13), 4),
        ]
    )
    picture = np.zeros((10, 10, 3), dtype=np.uint8)
    (person,) = pipeline.process(picture).people
    assert person.box == (0, 0.6, 0.7, 1)
    _unknown(person)


@pytest.mark.parametrize("error_type", [ValueError, RuntimeError, faces.cv2.error])
def test_faces_strangers_unknown_a_failed_fingerprint_only_clears_that_face(
    face_recognition, sharp_picture, error_type, caplog
):
    pipeline, detections, vectors, _, _ = face_recognition
    pipeline.add_item(1, "Bottle", "bottle", [sharp_picture])
    pipeline.detector.boxes = [("bottle", (0, 0, 100, 100))]
    detections.extend([_face((0, 0, 12, 12), 0), _face((14, 0, 24, 10), 1)])
    first, second = np.eye(128)[:2]
    pipeline.add_person(10, "First", [first])
    pipeline.add_person(20, "Second", [second])
    vectors.update({0: first, 1: second})
    for time in range(3):
        ready = pipeline.process(sharp_picture, arrived_at=time)
    vectors[0] = error_type("private model input or name")
    for time in (3, 4):
        result = pipeline.process(sharp_picture, arrived_at=time)
        assert result.items == ready.items
        _unknown(result.people[0])
        assert result.people[1] == ready.people[1]
    assert "private model input or name" not in caplog.text
    assert [record.getMessage().split()[-1] for record in caplog.records] == [error_type.__name__]


def test_faces_name_if_sure_failed_find_counts_as_a_gap_and_keeps_items(
    face_recognition, sharp_picture, monkeypatch, caplog
):
    pipeline, detections, vectors, _, _ = face_recognition
    pipeline.add_item(1, "Bottle", "bottle", [sharp_picture])
    pipeline.detector.boxes = [("bottle", (0, 0, 100, 100))]
    detections.append(_face((0, 0, 12, 12), 0))
    vectors[0] = np.eye(128)[0]
    pipeline.add_person(10, "First", [vectors[0]])
    for time in range(3):
        ready = pipeline.process(sharp_picture, arrived_at=time)
    assert ready.people[0].entity_id == 10

    def fail(_):
        raise RuntimeError("private model input or name")

    with monkeypatch.context() as patch:
        patch.setattr(pipeline.faces.models, "find", fail)
        for time in (3, 4):
            result = pipeline.process(sharp_picture, arrived_at=time)
            assert result.items == ready.items and result.people == []
        assert pipeline.faces.latest == {}
    recovered = pipeline.process(sharp_picture, arrived_at=5).people[0]
    _unknown(recovered)
    assert recovered.track_id == ready.people[0].track_id
    assert "private model input or name" not in caplog.text
    assert [record.getMessage().split()[-1] for record in caplog.records] == ["RuntimeError"]


@pytest.mark.parametrize("method", ["find", "fingerprint"])
def test_faces_strangers_unknown_does_not_swallow_base_exception(face_recognition, monkeypatch, method):
    pipeline, detections, vectors, _, _ = face_recognition
    detections.append(_face((0, 0, 5, 5), 0))
    vectors[0] = np.eye(128)[0]
    pipeline.add_person(10, "First", [vectors[0]])

    def interrupt(*_):
        raise KeyboardInterrupt

    monkeypatch.setattr(pipeline.faces.models, method, interrupt)
    with pytest.raises(KeyboardInterrupt):
        pipeline.process(np.zeros((10, 10, 3), dtype=np.uint8))
