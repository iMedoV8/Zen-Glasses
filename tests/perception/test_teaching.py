from io import BytesIO
from threading import Event

import numpy as np
import pytest
from PIL import Image

LEFT = (4, 30, 84, 110)
MID = (85, 80, 165, 160)
RIGHT = (162, 130, 242, 210)


def begin(pipeline, kind, *, connection=None, track_id=None, clock=lambda: 0):
    from zen_glasses.perception.teaching import Capture

    capture = Capture(clock)
    pipeline.start_capture(capture, connection, kind, track_id)
    return capture


def test_teach_start_picks_the_nearest_box_and_uses_the_decoded_jpeg(teaching_pipeline, sharp_picture):
    from zen_glasses.perception.detect import square_crop

    pipeline, detector = teaching_pipeline
    capture = begin(pipeline, "bottle")
    detector.boxes = [("bottle", LEFT), ("bottle", MID)]
    result = pipeline.process(sharp_picture).teaching
    assert result.capture is capture
    jpeg, fingerprints = result.example
    expected = BytesIO()
    square_crop(sharp_picture, MID).save(expected, "JPEG")
    assert jpeg == expected.getvalue()
    with Image.open(BytesIO(jpeg)) as saved:
        assert saved.size == (256, 256) and not saved.getexif()
        for model in pipeline.models.values():
            np.testing.assert_array_equal(model.embedder.crops[-1], np.asarray(saved))
    assert set(fingerprints) == {"trained-key", "frozen-key"}
    assert fingerprints["trained-key"][1] == np.array([1, 0], dtype="<f4").tobytes()


def test_teach_start_requires_the_latest_track_in_the_open_connection(teaching_pipeline, sharp_picture):
    pipeline, detector = teaching_pipeline
    connection = Event()
    pipeline.reset_tracks(connection)
    pipeline.add_item(1, "Bottle", "bottle", [sharp_picture])
    detector.boxes = [("bottle", LEFT), ("bottle", MID)]
    left, middle = pipeline.process(sharp_picture).items
    detector.boxes = [("bottle", LEFT)]
    pipeline.process(sharp_picture)
    for token, track, kind in [
        (connection, middle.track_id, None),
        (Event(), left.track_id, None),
        (connection, left.track_id, "cup"),
    ]:
        with pytest.raises(ValueError):
            begin(pipeline, kind, connection=token, track_id=track)
    capture = begin(pipeline, None, connection=connection, track_id=left.track_id)
    detector.boxes = [("bottle", LEFT), ("bottle", MID)]
    assert pipeline.process(sharp_picture).teaching.example
    assert capture.kind == "bottle" and capture.box == LEFT
    connection.set()
    with pytest.raises(ValueError):
        begin(pipeline, None, connection=connection, track_id=left.track_id)


@pytest.mark.parametrize("interruption", ["crossing", "missing", "other kind"])
def test_teach_start_skips_an_uncertain_picture_and_rechecks_before_collecting(
    teaching_pipeline, sharp_picture, interruption
):
    pipeline, detector = teaching_pipeline
    if interruption == "other kind":
        pipeline.add_item(1, "Cup", "cup", [sharp_picture])
    now = [0.0]
    capture = begin(pipeline, "bottle", clock=lambda: now[0])
    detector.boxes = [("bottle", MID), ("bottle", RIGHT)]
    assert pipeline.process(sharp_picture).teaching.example
    if interruption == "crossing":
        detector.boxes = [("bottle", MID), ("bottle", (110, 80, 190, 160))]
    elif interruption == "other kind":
        detector.boxes = [("cup", MID), ("bottle", (110, 80, 190, 160))]
    else:
        detector.boxes = []
    skipped = pipeline.process(sharp_picture).teaching
    assert skipped is None or skipped.example is None
    if interruption == "missing":
        now[0] = 0.7
    detector.boxes = [("bottle", MID)]
    first = pipeline.process(sharp_picture).teaching
    assert first.hint == "lost" and first.error is None and first.example is None
    set_view(pipeline, 1)
    assert pipeline.process(sharp_picture).teaching.example
    pipeline.clear_capture(capture)
    assert "bottle" not in detector.prompts


def test_teach_start_pauses_after_four_missed_pictures(teaching_pipeline, sharp_picture):
    pipeline, detector = teaching_pipeline
    now = [0.0]
    begin(pipeline, "bottle", clock=lambda: now[0])
    detector.boxes = [("bottle", MID)]
    assert pipeline.process(sharp_picture).teaching.example
    detector.boxes = []
    for _ in range(4):
        update = pipeline.process(sharp_picture).teaching
        assert update.hint == "lost" and update.error is None and update.example is None
    now[0] = 30
    assert pipeline.process(sharp_picture).teaching.error == (
        "I didn't get a new picture for 30 seconds. Try again."
    )


def test_teach_start_duplicate_boxes_allow_collection(teaching_pipeline, sharp_picture):
    pipeline, detector = teaching_pipeline
    pipeline.add_item(1, "Cup", "cup", [sharp_picture])
    begin(pipeline, "bottle")
    detector.boxes = [("cup", MID), ("bottle", MID), ("bottle", (86, 80, 166, 160))]
    assert pipeline.process(sharp_picture).teaching.example
    set_view(pipeline, 1)
    assert pipeline.process(sharp_picture).teaching.example


def test_teach_start_checks_visible_size_focus_and_starts_clock_after_prompts(
    teaching_pipeline, sharp_picture
):
    pipeline, detector = teaching_pipeline
    now = [0.0]
    capture = begin(pipeline, "bottle", clock=lambda: now[0])
    detector.on_prompts = lambda: now.__setitem__(0, 9.0)
    detector.boxes = [("bottle", (-25, 20, 63, 120))]
    assert pipeline.process(sharp_picture).teaching.hint == "too_small"
    assert capture.seconds_left() == 30
    now[0] = 12
    detector.boxes = [("bottle", (-25, 20, 65, 120))]
    assert pipeline.process(np.zeros_like(sharp_picture)).teaching.hint == "blurry"
    assert pipeline.process(sharp_picture).teaching.example
    for half_second in range(25, 39):
        now[0] = half_second * 0.5
        assert pipeline.process(sharp_picture).teaching.hint == "same_view"
    now[0] = 42
    assert pipeline.process(sharp_picture).teaching.error == (
        "I didn't get a new picture for 30 seconds. Try again."
    )


def test_teach_start_switches_after_three_consecutive_frames_to_the_nearest_dot_box(
    teaching_pipeline, sharp_picture
):
    pipeline, detector = teaching_pipeline
    pipeline.add_item(1, "Phone", "phone", [sharp_picture])
    pipeline.add_item(2, "Cup", "cup", [sharp_picture])
    capture = begin(pipeline, "button")
    # The phone misses the dot itself but its centre is 26 pixels away, within 12% of 248.
    near_dot = (133, 92, 167, 156)
    detector.boxes = [("cup", (4, 70, 126, 178)), ("phone", near_dot)]
    assert pipeline.process(sharp_picture).teaching.hint == "lost"
    detector.boxes = []
    assert pipeline.process(sharp_picture).teaching.hint == "lost"
    detector.boxes = [("cup", (4, 70, 126, 178)), ("phone", near_dot)]
    for _ in range(2):
        assert pipeline.process(sharp_picture).teaching.hint == "lost"
        assert capture.kind == "button"
    pipeline.process(sharp_picture)
    assert capture.kind == "phone"
    assert capture.box == near_dot


def test_teach_start_switches_on_the_first_dot_box_after_prompt_grace(teaching_pipeline, sharp_picture):
    pipeline, detector = teaching_pipeline
    pipeline.add_item(1, "Phone", "phone", [sharp_picture])
    now = [0.0]
    capture = begin(pipeline, "button", clock=lambda: now[0])
    detector.on_prompts = lambda: now.__setitem__(0, 8.0)
    assert pipeline.process(sharp_picture).teaching.hint == "lost"
    detector.on_prompts = lambda: None
    detector.boxes = [("phone", MID)]
    now[0] = 9.25
    assert pipeline.process(sharp_picture).teaching.hint == "lost"
    assert capture.kind == "button"
    now[0] = 9.5
    update = pipeline.process(sharp_picture).teaching
    assert capture.kind == "phone"
    assert update.example


def test_teach_start_keeps_kind_after_seeing_its_box_even_if_it_was_blurry(teaching_pipeline, sharp_picture):
    pipeline, detector = teaching_pipeline
    pipeline.add_item(1, "Phone", "phone", [sharp_picture])
    now = [0.0]
    capture = begin(pipeline, "cup", clock=lambda: now[0])
    detector.boxes = [("cup", MID), ("phone", MID)]
    assert pipeline.process(np.zeros_like(sharp_picture)).teaching.hint == "blurry"
    now[0] = 2
    detector.boxes = [("phone", MID)]
    for _ in range(3):
        assert pipeline.process(sharp_picture).teaching.hint == "lost"
    assert pipeline.process(sharp_picture).teaching.hint == "lost"
    assert capture.kind == "cup"


def test_mine_model_switch_shared_key_embeds_once_and_prepares_both_galleries(
    teaching_pipeline, sharp_picture
):
    pipeline, detector = teaching_pipeline
    trained, untrained = pipeline.models.values()
    untrained.model_key = trained.model_key
    begin(pipeline, "bottle")
    detector.boxes = [("bottle", MID)]
    result = pipeline.process(sharp_picture).teaching
    assert len(trained.embedder.crops) == 1 and not untrained.embedder.crops
    assert set(result.example[1]) == {trained.model_key}
    prepared = pipeline.prepare_item("Bottle", "bottle", {trained.model_key: np.array([[1, 0]])})
    assert all(model.gallery.best_match([1, 0]) == (None, 0) for model in pipeline.models.values())
    prepared.bind(1)
    pipeline.publish_item(prepared)
    assert all(model.gallery.best_match([1, 0]) == (1, 1) for model in pipeline.models.values())


@pytest.mark.parametrize("missed", [1, 3])
def test_teach_start_continues_after_a_short_gap_when_no_other_box_was_seen(
    teaching_pipeline, sharp_picture, missed
):
    pipeline, detector = teaching_pipeline
    begin(pipeline, "bottle")
    detector.boxes = [("bottle", MID)]
    assert pipeline.process(sharp_picture).teaching.example
    for view in (1, 2):
        detector.boxes = []
        for _ in range(missed):
            assert pipeline.process(sharp_picture).teaching.hint == "lost"
        detector.boxes = [("bottle", MID)]
        set_view(pipeline, view)
        returned = pipeline.process(sharp_picture).teaching
        if missed == 1:
            assert returned.example
        else:
            assert returned.example is None
            assert pipeline.process(sharp_picture).teaching.example


@pytest.mark.parametrize("when", ["before", "during", "after"])
def test_teach_start_rechecks_after_a_gap_even_if_another_box_was_seen(
    teaching_pipeline, sharp_picture, when
):
    pipeline, detector = teaching_pipeline
    now = [0.0]
    begin(pipeline, "bottle", clock=lambda: now[0])
    detector.boxes = [("bottle", MID)] + ([("bottle", RIGHT)] if when == "before" else [])
    assert pipeline.process(sharp_picture).teaching.example
    detector.boxes = [("bottle", MID)]
    set_view(pipeline, 1)
    assert pipeline.process(sharp_picture).teaching.example
    detector.boxes = [("bottle", RIGHT)] if when == "during" else []
    assert pipeline.process(sharp_picture).teaching.hint == "lost"
    detector.boxes = [("bottle", MID)] + ([("bottle", RIGHT)] if when == "after" else [])
    now[0] = 0.7
    set_view(pipeline, 2)
    assert pipeline.process(sharp_picture).teaching.example is None
    assert pipeline.process(sharp_picture).teaching.example


def set_view(pipeline, number):
    angle = number * 0.4
    for index, model in enumerate(pipeline.models.values()):
        model.embedder.values = [np.cos(angle + index * np.pi / 2), np.sin(angle + index * np.pi / 2)]


@pytest.mark.parametrize("choice", ["same item", "lookalike", "two items"])
def test_teach_no_retraining_refinds_after_three_seconds_with_new_track(
    teaching_pipeline, sharp_picture, choice
):
    pipeline, detector = teaching_pipeline
    now = [0.0]
    capture = begin(pipeline, "bottle", clock=lambda: now[0])
    detector.boxes = [("bottle", MID)]
    assert pipeline.process(sharp_picture).teaching.example
    previous = capture.track_id
    detector.boxes = []
    for now[0] in (0.5, 1.0, 1.5, 2.0):
        pipeline.process(sharp_picture)
    now[0] = 3.0
    set_view(pipeline, 4 if choice == "lookalike" else 1)
    detector.boxes = [("bottle", MID)]
    if choice == "two items":
        detector.boxes.extend([("bottle", (105, 80, 185, 160)), ("bottle", (70, 80, 150, 160))])
    embedder = pipeline.models["trained"].embedder
    calls = len(embedder.crops)
    first = pipeline.process(sharp_picture)
    assert first.items[0].track_id != previous
    assert first.teaching.example is None and first.teaching.error is None
    assert capture.track_id == previous
    assert first.teaching.hint == ("two_items" if choice == "two items" else "lost")
    assert len(embedder.crops) - calls == (2 if choice == "two items" else 1)
    second = pipeline.process(sharp_picture).teaching
    if choice == "same item":
        assert second.example and second.hint is None and capture.track_id == first.items[0].track_id
    else:
        assert second.example is None and second.hint == first.teaching.hint


def test_teach_no_retraining_skips_almost_identical_view(teaching_pipeline, sharp_picture):
    pipeline, detector = teaching_pipeline
    begin(pipeline, "bottle")
    detector.boxes = [("bottle", MID)]
    assert pipeline.process(sharp_picture).teaching.example
    pipeline.models["trained"].embedder.values = [8, 1]
    repeated = pipeline.process(sharp_picture).teaching
    assert repeated.example is None and repeated.hint == "same_view"
    set_view(pipeline, 1)
    assert pipeline.process(sharp_picture).teaching.example


def test_teach_no_retraining_plain_sharp_crop_passes_on_replay(teaching_pipeline):
    pipeline, detector = teaching_pipeline
    frame = np.full((248, 248, 3), 100, dtype=np.uint8)
    frame[:, 125:] = 140
    begin(pipeline, "bottle")
    detector.boxes = [("bottle", MID)]
    assert pipeline.process(frame).teaching.example is not None


def test_teach_no_retraining_motion_blur_fails_from_first_crop(teaching_pipeline):
    import cv2

    pipeline, detector = teaching_pipeline
    frame = np.random.default_rng(314).integers(0, 256, (248, 248, 3), dtype=np.uint8)
    begin(pipeline, "bottle")
    detector.boxes = [("bottle", MID)]
    for length in (17, 21, 25):
        blurred = cv2.blur(frame, (length, 1))
        assert pipeline.process(blurred).teaching.hint == "blurry"


def test_teach_no_retraining_one_miss_at_half_a_second_keeps_the_track(teaching_pipeline, sharp_picture):
    pipeline, detector = teaching_pipeline
    now = [0.0]
    begin(pipeline, "bottle", clock=lambda: now[0])
    detector.boxes = [("bottle", MID)]
    assert pipeline.process(sharp_picture).teaching.example
    detector.boxes = []
    now[0] = 0.25
    assert pipeline.process(sharp_picture).teaching.hint == "lost"
    detector.boxes = [("bottle", MID)]
    set_view(pipeline, 4)  # Below the identity threshold, but still the same track.
    now[0] = 0.5
    assert pipeline.process(sharp_picture).teaching.example


def test_teach_no_retraining_refind_uses_all_views_with_a_trusted_match_and_a_clear_lead(
    teaching_pipeline, sharp_picture, monkeypatch
):
    pipeline, detector = teaching_pipeline
    now = [0.0]
    begin(pipeline, "bottle", clock=lambda: now[0])
    detector.boxes = [("bottle", MID)]
    for view in range(3):
        set_view(pipeline, view)
        assert pipeline.process(sharp_picture).teaching.example

    angles = iter([1.5, -0.9, 1.2, -0.45, 1.2, -0.65, 1.2, -0.45, 1.2, -0.65, 1.2, -0.65])

    def fingerprint(crops):
        assert len(crops) == 1
        angle = next(angles)
        return np.array([[np.cos(angle), np.sin(angle)]])

    monkeypatch.setattr(pipeline.models["trained"].embedder, "embed", fingerprint)
    detector.boxes.append(("bottle", (110, 80, 190, 160)))
    now[0] = 1
    outcomes = []
    for _ in range(6):
        update = pipeline.process(sharp_picture).teaching
        outcomes.append((update.hint, update.example is not None))
    assert outcomes == [
        ("lost", False),  # Above the cutoff against a recent view, below it against trusted views.
        ("two_items", False),  # Both match, with less than 0.05 between them.
        ("lost", False),  # A clear lead starts a new streak.
        ("two_items", False),  # Another close score breaks the streak.
        ("lost", False),
        (None, True),  # Two consecutive wins. The trusted score alone can't beat the other box.
    ]


def test_teach_no_retraining_pins_the_active_matcher_for_the_attempt(teaching_pipeline, sharp_picture):
    pipeline, detector = teaching_pipeline
    pipeline.set_object_model("untrained")
    begin(pipeline, "bottle")
    detector.boxes = [("bottle", MID)]
    assert pipeline.process(sharp_picture).teaching.example
    pipeline.set_object_model("trained")
    pipeline.models["untrained"].embedder.values = [0.4, 0.9]
    assert pipeline.process(sharp_picture).teaching.example
