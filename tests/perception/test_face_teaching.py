from math import sqrt
from threading import Event

import numpy as np
import pytest
from PIL import Image
from test_teaching import LEFT, MID, RIGHT, begin

from zen_glasses.perception.faces import Face
from zen_glasses.perception.fingerprints import FACE_EXAMPLES, fingerprint_bytes
from zen_glasses.perception.gallery import Gallery
from zen_glasses.perception.pipeline import ModelNotReady
from zen_glasses.perception.tracker import MAX_MISSED_FRAMES

FIRST, SECOND, OTHER = np.eye(128, dtype=np.float32)[:3]
LOST = "I lost track of the face. Try again with just that person in view."
TIMEOUT = "I did not get 10 clear pictures of the face in time. Try again."
CHANGED = "The face changed while I was learning it. Try again with just that person in view."
MODEL_FAILURE = "I could not learn the face. Try again."


class FaceModels:
    model_key = "made-up-face-key"

    def __init__(self):
        self.boxes = [(0, MID)]
        self.vectors = {0: FIRST}
        self.calls = []
        self.find_fails = False
        self.after_fingerprint = lambda: None

    def find(self, _):
        if self.find_fails:
            raise RuntimeError("private model detail")
        return tuple(Face(box, ((index, 0),) * 5, 0.95) for index, box in self.boxes)

    def fingerprint(self, _, face):
        index = face.landmarks[0][0]
        self.calls.append(index)
        vector = self.vectors.get(index, OTHER)
        if isinstance(vector, Exception):
            raise vector
        self.after_fingerprint()
        return vector


@pytest.fixture
def brain(teaching_pipeline):
    pipeline, detector = teaching_pipeline
    models = FaceModels()
    pipeline.enable_faces(models, 0.363)
    return pipeline, detector, models


def begin_face(pipeline, *, clock=lambda: 0, connection=None, track_id=None):
    from zen_glasses.perception.faces import FaceCapture

    capture = FaceCapture(clock)
    pipeline.start_face_capture(capture, connection, track_id)
    return capture


def collected(result, capture, vector=FIRST):
    from zen_glasses.perception.faces import FaceCaptureUpdate

    update = result.teaching
    assert isinstance(update, FaceCaptureUpdate)
    assert update.capture is capture and update.error is None and update.example is None
    assert update.fingerprint == fingerprint_bytes(vector)


def failed(result, message):
    update = result.teaching
    assert update.error == message and update.example is None and update.fingerprint is None


def test_teach_start_face_capture_with_no_items_never_uses_words_or_encodes_a_picture(
    brain, sharp_picture, monkeypatch
):
    pipeline, detector, models = brain
    monkeypatch.setattr(detector, "set_prompts", lambda _: pytest.fail("Face teaching set item words"))
    monkeypatch.setattr(Image.Image, "save", lambda *_: pytest.fail("Face teaching encoded a picture"))
    now = [0]
    capture = begin_face(pipeline, clock=lambda: now[0])
    assert not hasattr(capture, "kind")
    now[0] = 9
    assert capture.before_prompts()
    capture.after_prompts()
    assert capture.seconds_left() == 1

    pipeline.refresh_prompts()
    result = pipeline.process(sharp_picture)
    collected(result, capture)
    assert result.items == [] and len(result.people) == 1
    assert models.calls == [0] and capture.seconds_left() == 1
    now[0] = 10
    assert not capture.before_prompts()
    failed(pipeline.process(sharp_picture), TIMEOUT)
    assert models.calls == [0]
    pipeline.clear_capture(capture)
    assert pipeline.process(sharp_picture).teaching is None


def test_teach_start_item_capture_with_faces_on_returns_only_an_item_example(brain, sharp_picture):
    pipeline, detector, models = brain
    detector.boxes = [("bottle", MID)]
    item = begin(pipeline, "bottle")
    result = pipeline.process(sharp_picture)
    assert len(result.people) == 1 and result.teaching.capture is item
    assert result.teaching.example is not None and not hasattr(result.teaching, "fingerprint")
    assert models.calls == [] and detector.prompts == ["bottle"]
    pipeline.clear_capture(item)
    assert detector.prompts == []


@pytest.mark.parametrize("unavailable", ["faces", "detector", "active_slot"])
def test_teach_start_face_requires_all_recognition_assets(brain, unavailable):
    pipeline, _, _ = brain
    setattr(pipeline, unavailable, None)
    with pytest.raises(ModelNotReady):
        begin_face(pipeline)


def test_teach_start_tapped_face_requires_latest_face_track_and_same_headset(brain, sharp_picture):
    pipeline, detector, models = brain
    headset = Event()
    pipeline.reset_tracks(headset)
    pipeline.add_item(1, "Bottle", "bottle", [sharp_picture])
    detector.boxes = [("bottle", MID)]
    models.boxes = [(0, LEFT), (1, RIGHT)]
    models.vectors[1] = SECOND
    frame = pipeline.process(sharp_picture)
    item_id = frame.items[0].track_id
    left_id, right_id = [person.track_id for person in frame.people]
    assert item_id not in (left_id, right_id)

    models.boxes = [(1, RIGHT)]
    pipeline.process(sharp_picture)
    for token, track_id in ((headset, item_id), (headset, left_id), (Event(), right_id), (None, right_id)):
        with pytest.raises(ValueError):
            begin_face(pipeline, connection=token, track_id=track_id)
    with pytest.raises(ValueError):
        begin(pipeline, None, connection=headset, track_id=right_id)
    capture = begin_face(pipeline, connection=headset, track_id=right_id)
    moved = (155, 131, 235, 211)
    models.boxes = [(1, moved)]
    collected(pipeline.process(sharp_picture), capture, SECOND)
    assert (capture.box, capture.track_id) == (moved, right_id)

    pipeline.clear_capture(capture)
    pipeline.reset_tracks(headset)
    with pytest.raises(ValueError):
        begin_face(pipeline, connection=headset, track_id=right_id)
    headset.set()
    with pytest.raises(ValueError):
        begin_face(pipeline, connection=headset)


@pytest.mark.parametrize("tie", [False, True])
def test_teach_start_face_selects_largest_with_detector_order_for_equal_sizes(brain, sharp_picture, tie):
    pipeline, _, models = brain
    capture = begin_face(pipeline)
    models.boxes = []
    assert pipeline.process(sharp_picture).teaching is None and capture.track_id is None
    models.boxes = [(1, RIGHT if tie else (170, 130, 242, 210)), (0, LEFT)]
    models.vectors[1] = SECOND
    collected(pipeline.process(sharp_picture), capture, SECOND if tie else FIRST)
    assert models.calls == ([1] if tie else [0])


@pytest.mark.parametrize("blurry", [False, True])
def test_teach_start_face_skip_keeps_the_same_face_and_checks_only_the_original_box(
    brain, sharp_picture, blurry
):
    pipeline, _, models = brain
    capture = begin_face(pipeline)
    box = (0, 20, 63, 120) if not blurry else (0, 20, 64, 120)
    picture = sharp_picture.copy()
    if blurry:
        picture[20:120, :64] = 0
    models.boxes = [(0, box), (1, RIGHT[:-1] + (204,))]
    # The narrow box is still larger by area than the other face.
    result = pipeline.process(picture)
    chosen = result.people[0].track_id
    assert capture.track_id == chosen and result.teaching is None
    assert models.calls == []
    models.boxes = [(1, (152, 120, 246, 230)), (0, (0, 20, 64, 120))]
    collected(pipeline.process(sharp_picture), capture)
    assert capture.track_id == chosen and models.calls == [0]


@pytest.mark.parametrize("duplicate", [(85, 80, 165, 160), (86, 80, 166, 160)])
def test_faces_learn_on_naming_overlap_stops_even_in_first_picture(brain, sharp_picture, duplicate):
    pipeline, _, models = brain
    begin_face(pipeline)
    models.boxes.append((1, duplicate))
    failed(pipeline.process(sharp_picture), LOST)
    assert models.calls == []


@pytest.mark.parametrize("other_seen", ["never", "before", "during", "after"])
def test_faces_learn_on_naming_gap_only_allows_the_same_face_when_alone(brain, sharp_picture, other_seen):
    pipeline, _, models = brain
    capture = begin_face(pipeline)
    if other_seen == "before":
        models.boxes.append((1, RIGHT))
    collected(pipeline.process(sharp_picture), capture)
    chosen = capture.track_id

    models.boxes = [(1, RIGHT)] if other_seen == "during" else []
    assert pipeline.process(sharp_picture).teaching is None
    models.boxes = [(0, (86, 81, 166, 161))]
    if other_seen == "after":
        models.boxes.append((1, RIGHT))
    result = pipeline.process(sharp_picture)
    if other_seen == "never":
        collected(result, capture)
        assert models.calls == [0, 0]
    else:
        failed(result, LOST)
        assert models.calls == [0]
    assert capture.track_id == chosen


@pytest.mark.parametrize("failed_find", [False, True])
def test_faces_learn_on_naming_four_misses_end_capture_without_fingerprinting_a_replacement(
    brain, sharp_picture, failed_find, caplog
):
    pipeline, _, models = brain
    capture = begin_face(pipeline)
    collected(pipeline.process(sharp_picture), capture)
    models.find_fails = failed_find
    models.boxes = [(1, RIGHT)]
    for _ in range(MAX_MISSED_FRAMES):
        assert pipeline.process(sharp_picture).teaching is None
    failed(pipeline.process(sharp_picture), LOST)
    assert models.calls == [0]
    assert "private model detail" not in caplog.text


@pytest.mark.parametrize("just_below", [False, True])
def test_faces_learn_on_naming_live_cutoff_accepts_equality(brain, sharp_picture, just_below):
    pipeline, _, models = brain
    capture = begin_face(pipeline)
    candidate = (0.363 * FIRST + sqrt(1 - 0.363**2) * SECOND).astype(np.float32)
    reference = Gallery(128)
    reference.add(1, np.stack([FIRST]))
    _, score = reference.best_match(candidate)
    pipeline.faces.threshold = np.nextafter(score, 1) if just_below else score
    collected(pipeline.process(sharp_picture), capture)
    models.vectors[0] = candidate
    result = pipeline.process(sharp_picture)
    if just_below:
        failed(result, CHANGED)
    else:
        collected(result, capture, candidate)


def test_faces_learn_on_naming_slow_drift_compares_to_the_first_fingerprint(brain, sharp_picture):
    pipeline, _, models = brain
    capture = begin_face(pipeline)
    collected(pipeline.process(sharp_picture), capture)
    models.vectors[0] = FIRST + SECOND
    collected(pipeline.process(sharp_picture), capture, FIRST + SECOND)
    models.vectors[0] = SECOND
    failed(pipeline.process(sharp_picture), CHANGED)


@pytest.mark.parametrize("selected", [0, 5])
def test_faces_learn_on_naming_reuses_recognition_and_only_adds_the_chosen_fingerprint(
    brain, sharp_picture, selected
):
    pipeline, detector, models = brain
    pipeline.add_item(1, "Bottle", "bottle", [sharp_picture])
    detector.boxes = [("bottle", MID)]
    pipeline.add_person(10, "Known person", [FIRST])
    models.boxes = [
        (index, (x, y, x + 70, y + 70))
        for index, (x, y) in enumerate((x, y) for y in (0, 100) for x in (0, 80, 160))
    ]
    headset = Event()
    pipeline.reset_tracks(headset)
    for time in range(3):
        ordinary = pipeline.process(sharp_picture, arrived_at=time)
    capture = begin_face(pipeline, connection=headset, track_id=ordinary.people[selected].track_id)

    models.calls.clear()
    skipped = pipeline.process(np.zeros_like(sharp_picture), arrived_at=3)
    assert skipped.teaching is None and models.calls == list(range(5))
    models.calls.clear()
    teaching = pipeline.process(sharp_picture, arrived_at=4)
    collected(teaching, capture, FIRST if selected == 0 else OTHER)
    assert teaching.people == ordinary.people and teaching.items == ordinary.items
    assert models.calls == list(range(5)) + ([5] if selected == 5 else [])


@pytest.mark.parametrize("recognized", [False, True])
def test_faces_learn_on_naming_failed_fingerprint_is_not_retried_and_other_matches_keep_working(
    brain, sharp_picture, recognized, caplog
):
    pipeline, detector, models = brain
    pipeline.add_item(1, "Bottle", "bottle", [sharp_picture])
    detector.boxes = [("bottle", MID)]
    models.boxes = [(0, LEFT), (1, RIGHT)]
    models.vectors[0] = ValueError("private fingerprint detail")
    if recognized:
        pipeline.add_person(10, "Known person", [OTHER])
    for time in range(3):
        ordinary = pipeline.process(sharp_picture, arrived_at=time)
    begin_face(pipeline)
    models.calls.clear()
    result = pipeline.process(sharp_picture, arrived_at=3)
    failed(result, MODEL_FAILURE)
    assert result.people == ordinary.people and result.items == ordinary.items
    assert models.calls == ([0, 1] if recognized else [0])
    assert "private fingerprint detail" not in caplog.text


@pytest.mark.parametrize("stop", ["cancelled", "complete", "disconnected", "timeout"])
def test_faces_learn_on_naming_rechecks_cancellation_and_deadline_after_fingerprint(
    brain, sharp_picture, stop
):
    pipeline, _, models = brain
    headset = Event()
    pipeline.reset_tracks(headset)
    now = [0]
    capture = begin_face(pipeline, connection=headset, clock=lambda: now[0])
    reasons = {
        "cancelled": capture.cancelled.set,
        "complete": capture.complete.set,
        "disconnected": headset.set,
        "timeout": lambda: now.__setitem__(0, 10),
    }
    models.after_fingerprint = reasons[stop]
    result = pipeline.process(sharp_picture)
    assert models.calls == [0]
    if stop == "timeout":
        failed(result, TIMEOUT)
    else:
        assert result.teaching is None
        assert pipeline.process(sharp_picture).teaching is None and models.calls == [0]


@pytest.mark.parametrize("mode", ["new", "known", "not in gallery"])
def test_faces_learn_on_naming_prepare_bind_publish_preserve_old_gallery_until_success(brain, mode):
    pipeline, _, _ = brain
    pipeline.add_person(1, "Keep", [OTHER])
    if mode == "known":
        pipeline.add_person(2, "Add to", [FIRST])
    original_gallery = pipeline.faces.gallery
    original_names = pipeline.faces.names.copy()
    new_id = 3 if mode == "new" else 2

    with pytest.raises(ValueError):
        pipeline.prepare_person("Add to", [SECOND] * (FACE_EXAMPLES - 1))
    with pytest.raises(ValueError):
        pipeline.prepare_person("Add to", [SECOND] * (FACE_EXAMPLES - 1) + [np.zeros(128)])
    prepared = pipeline.prepare_person("Add to", [SECOND] * FACE_EXAMPLES)
    prepared.bind(new_id)
    assert pipeline.faces.gallery is original_gallery and pipeline.faces.names == original_names
    assert original_gallery.best_match(SECOND, {new_id})[1] == 0
    pipeline.publish_person(prepared)
    assert pipeline.faces.names == {1: "Keep", new_id: "Add to"}
    assert pipeline.faces.gallery.best_match(SECOND) == (new_id, 1)
    assert pipeline.faces.gallery.best_match(OTHER) == (1, 1)
    assert list(pipeline.faces.gallery._entities).count(new_id) == FACE_EXAMPLES + (mode == "known")
