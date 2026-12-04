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
def test_teach_start_skips_an_uncertain_picture_and_never_collects_the_replacement(
    teaching_pipeline, sharp_picture, interruption
):
    pipeline, detector = teaching_pipeline
    if interruption == "other kind":
        pipeline.add_item(1, "Cup", "cup", [sharp_picture])
    capture = begin(pipeline, "bottle")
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
    detector.boxes = [("bottle", MID)]
    failed = pipeline.process(sharp_picture).teaching
    assert failed.error and failed.example is None
    pipeline.clear_capture(capture)
    assert "bottle" not in detector.prompts


def test_teach_start_fails_after_four_missed_pictures(teaching_pipeline, sharp_picture):
    pipeline, detector = teaching_pipeline
    begin(pipeline, "bottle")
    detector.boxes = [("bottle", MID)]
    assert pipeline.process(sharp_picture).teaching.example
    detector.boxes = []
    assert [pipeline.process(sharp_picture).teaching for _ in range(3)] == [None] * 3
    assert pipeline.process(sharp_picture).teaching.error


def test_teach_start_duplicate_boxes_allow_collection(teaching_pipeline, sharp_picture):
    pipeline, detector = teaching_pipeline
    pipeline.add_item(1, "Cup", "cup", [sharp_picture])
    begin(pipeline, "bottle")
    detector.boxes = [("cup", MID), ("bottle", MID), ("bottle", (86, 80, 166, 160))]
    assert pipeline.process(sharp_picture).teaching.example
    assert pipeline.process(sharp_picture).teaching.example


def test_teach_start_checks_visible_size_focus_and_starts_clock_after_prompts(
    teaching_pipeline, sharp_picture
):
    pipeline, detector = teaching_pipeline
    now = [0.0]
    capture = begin(pipeline, "bottle", clock=lambda: now[0])
    detector.on_prompts = lambda: now.__setitem__(0, 9.0)
    detector.boxes = [("bottle", (-25, 20, 63, 120))]
    assert pipeline.process(sharp_picture).teaching is None
    assert capture.seconds_left() == 10
    now[0] = 12
    detector.boxes = [("bottle", (-25, 20, 65, 120))]
    assert pipeline.process(np.zeros_like(sharp_picture)).teaching is None
    assert pipeline.process(sharp_picture).teaching.example
    now[0] = 19
    assert pipeline.process(sharp_picture).teaching.error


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
    assert pipeline.process(sharp_picture).teaching is None
    detector.boxes = []
    assert pipeline.process(sharp_picture).teaching is None
    detector.boxes = [("cup", (4, 70, 126, 178)), ("phone", near_dot)]
    for _ in range(2):
        assert pipeline.process(sharp_picture).teaching is None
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
    assert pipeline.process(sharp_picture).teaching is None
    detector.on_prompts = lambda: None
    detector.boxes = [("phone", MID)]
    now[0] = 9.25
    assert pipeline.process(sharp_picture).teaching is None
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
    assert pipeline.process(np.zeros_like(sharp_picture)).teaching is None
    now[0] = 2
    detector.boxes = [("phone", MID)]
    for _ in range(3):
        assert pipeline.process(sharp_picture).teaching is None
    assert "lost track" in pipeline.process(sharp_picture).teaching.error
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
    for _ in range(2):  # a second gap counts from zero again
        detector.boxes = [("bottle", MID)]
        assert pipeline.process(sharp_picture).teaching.example
        detector.boxes = []
        assert [pipeline.process(sharp_picture).teaching for _ in range(missed)] == [None] * missed
    detector.boxes = [("bottle", MID)]
    assert pipeline.process(sharp_picture).teaching.example


@pytest.mark.parametrize("when", ["before", "during", "after"])
def test_teach_start_fails_after_a_gap_if_another_box_was_ever_seen(teaching_pipeline, sharp_picture, when):
    pipeline, detector = teaching_pipeline
    begin(pipeline, "bottle")
    detector.boxes = [("bottle", MID)] + ([("bottle", RIGHT)] if when == "before" else [])
    assert pipeline.process(sharp_picture).teaching.example
    detector.boxes = [("bottle", MID)]
    assert pipeline.process(sharp_picture).teaching.example
    detector.boxes = [("bottle", RIGHT)] if when == "during" else []
    assert pipeline.process(sharp_picture).teaching is None
    detector.boxes = [("bottle", MID)] + ([("bottle", RIGHT)] if when == "after" else [])
    failed = pipeline.process(sharp_picture).teaching
    assert failed.error and failed.example is None
