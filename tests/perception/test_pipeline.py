import numpy as np
import pytest

from zen_glasses.perception.detect import square_crop


class FakeDetector:
    def __init__(self):
        self.calls = []
        self.prompts = []
        self.boxes = [(0, 0, 10, 10)]

    def set_prompts(self, prompts):
        self.prompts.append(prompts)

    def detect(self, frame):
        self.calls.append(frame.copy())
        return [{"box": box, "prompt": "bottle", "conf": 0.9} for box in self.boxes]


class ColourEmbedder:
    dim = 2

    def __init__(self, name, swap=False):
        self.name = name
        self.swap = swap

    def embed(self, crops):
        assert all(crop.dtype == np.uint8 for crop in crops)
        vectors = np.array([crop[crop.shape[0] // 2, crop.shape[1] // 2, [0, 2]] for crop in crops])
        return vectors[:, ::-1] if self.swap else vectors


@pytest.fixture
def pipeline_setup():
    from zen_glasses.perception.matcher import ObjectMatcher
    from zen_glasses.perception.pipeline import PerceptionPipeline

    detector = FakeDetector()
    models = {
        "trained": ObjectMatcher(ColourEmbedder("zen-ft"), 0.8, "us", "cpu"),
        "untrained": ObjectMatcher(ColourEmbedder("dinov3-frozen", swap=True), 0.95, "pretrained", "cpu"),
    }
    return PerceptionPipeline(detector, models), detector, models


@pytest.fixture
def frame():
    picture = np.zeros((10, 20, 3), dtype=np.uint8)
    picture[:, :10] = [0, 0, 255]  # Red in BGR.
    picture[:, 10:] = [100, 0, 150]
    return picture


def teach(pipeline, frame, entity=1, name="Ahmed's bottle", kind="bottle"):
    crop = np.asarray(square_crop(frame, (0, 0, 10, 10)))
    pipeline.add_item(entity, name, kind, [crop])


def test_mine_find_objects_only_taught_kinds_and_prompt_changes(pipeline_setup, frame):
    pipeline, detector, _ = pipeline_setup
    assert pipeline.process(frame).items == []
    assert detector.calls == []
    teach(pipeline, frame)
    pipeline.process(frame)
    pipeline.process(frame)
    teach(pipeline, frame, 2, "Another bottle")
    pipeline.process(frame)
    teach(pipeline, frame, 3, "Bag", "bag")
    pipeline.process(frame)
    assert detector.prompts == [["bottle"], ["bag", "bottle"]]
    np.testing.assert_array_equal(detector.calls[0], frame)


def test_mine_name_only_if_sure_uses_rgb_crops_and_three_consecutive_matches(pipeline_setup, frame):
    pipeline, _, _ = pipeline_setup
    pipeline.add_item(1, "Ahmed's bottle", "bottle", [np.full_like(frame, [255, 0, 0])])
    items = [pipeline.process(frame).items[0] for _ in range(3)]
    assert [item.entity_id for item in items] == [None, None, 1]
    assert items[-1].label == "Ahmed's bottle"
    assert items[-1].confidence == pytest.approx(1)
    assert items[-1].box == (0, 0, 0.5, 1)
    frame[:, :10] = [255, 0, 0]
    unsure = pipeline.process(frame).items[0]
    assert (unsure.entity_id, unsure.label, unsure.confidence) == (None, None, 0)
    frame[:, :10] = [0, 0, 255]
    assert pipeline.process(frame).items[0].label is None


def test_mine_name_only_if_sure_kind_filter_and_best_lookalike(pipeline_setup, frame):
    pipeline, detector, _ = pipeline_setup
    teach(pipeline, frame, 2, "Only a bag", "bag")
    pipeline.add_item(1, "My bottle", "bottle", [np.full_like(frame, [230, 0, 50])])
    detector.boxes = [(10, 0, 20, 10), (0, 0, 10, 10)]
    for _ in range(3):
        result = pipeline.process(frame)
    assert [item.entity_id for item in result.items] == [None, 1]


def test_mine_find_objects_bad_boxes_are_skipped_and_partial_boxes_clamped(pipeline_setup, frame):
    pipeline, detector, _ = pipeline_setup
    teach(pipeline, frame)
    detector.boxes = [(0, 0, 0, 0), (21, 0, 30, 10), (-2, -3, 10, 12), (np.nan, 0, 10, 12)]
    result = pipeline.process(frame)
    assert [item.box for item in result.items] == [(0, 0, 0.5, 1)]


def test_mine_model_switch_restarts_names_with_own_gallery_and_threshold(pipeline_setup, frame):
    pipeline, _, models = pipeline_setup
    teach(pipeline, frame)
    for _ in range(3):
        result = pipeline.process(frame)
    assert result.items[0].entity_id == 1 and result.model_name == "zen-ft"
    assert models["trained"].gallery.best_match(np.array([1, 0])) == (1, 1)
    assert models["untrained"].gallery.best_match(np.array([0, 1])) == (1, 1)
    pipeline.set_object_model("untrained")
    results = [pipeline.process(frame) for _ in range(3)]
    assert [result.items[0].entity_id for result in results] == [None, None, 1]
    assert results[-1].trained_by == "pretrained"
    frame[:, :10] = [100, 0, 150]
    for _ in range(3):
        result = pipeline.process(frame)
    assert result.items[0].entity_id is None


def test_remind_fire_pipeline_model_switch_and_new_connection_reset_run(teaching_pipeline, sharp_picture):
    pipeline, detector = teaching_pipeline
    detector.boxes = [("bottle", (0, 0, 200, 200))]
    pipeline.add_item(1, "Bottle", "bottle", [sharp_picture])

    def confirm(start):
        first, second, third = (
            pipeline.process(sharp_picture, arrived_at=start + offset).items[0] for offset in (0, 0.5, 1)
        )
        assert first.confirmed_since is None and second.confirmed_since is None
        assert third.confirmed_since == start
        return third.track_id

    track = confirm(0)
    pipeline.set_object_model("untrained")
    assert confirm(10) == track
    pipeline.reset_tracks()
    assert confirm(20) > track


@pytest.mark.parametrize("slot", ["trained", "untrained"])
def test_forget_delete_all_pipeline_keeps_other_item_confirmed_across_forget(pipeline_setup, frame, slot):
    pipeline, detector, models = pipeline_setup
    frame[:, 10:] = [255, 0, 0]
    detector.boxes = [(0, 0, 10, 10), (10, 0, 20, 10)]
    teach(pipeline, frame, 1, "Red bottle")
    pipeline.add_item(2, "Blue bottle", "bottle", [np.full_like(frame, [0, 0, 255])])
    pipeline.set_object_model(slot)
    for time in (10, 11, 12):
        result = pipeline.process(frame, arrived_at=time)
    forgotten, kept = result.items
    assert (forgotten.entity_id, kept.entity_id, kept.confirmed_since) == (1, 2, 10)
    assert set(pipeline._latest) == {forgotten.track_id, kept.track_id}

    pipeline.forget(1)
    assert set(pipeline._items) == {2}
    assert pipeline._latest == {}
    assert pipeline._tracker.confirmed_since(forgotten.track_id) is None
    for model in models.values():
        assert model.gallery.best_match(np.array([1, 0]), {1}) == (None, 0)
        assert model.gallery.best_match(np.array([1, 0]), {2})[0] == 2
    assert pipeline.process(frame, arrived_at=13).items[1] == kept

    pipeline.set_object_model("untrained" if slot == "trained" else "trained")
    for time in (20, 21, 22):
        result = pipeline.process(frame, arrived_at=time)
    assert [item.entity_id for item in result.items] == [None, 2]
    assert result.items[1].confirmed_since == 20


def test_forget_delete_all_pipeline_clears_items_both_galleries_tracks_and_latest(pipeline_setup, frame):
    pipeline, _, models = pipeline_setup
    teach(pipeline, frame)
    for time in (1, 2, 3):
        result = pipeline.process(frame, arrived_at=time)
    found = result.items[0]
    assert found.entity_id == 1 and pipeline._latest
    galleries = [model.gallery for model in models.values()]
    # An example with no item entry must also be removed by a full reset.
    galleries[0].add(99, np.array([[1, 0]]))

    pipeline.forget(None)
    assert pipeline._items == {} and pipeline._latest == {}
    assert pipeline._tracker.confirmed_since(found.track_id) is None
    assert all(gallery.best_match(np.array([1, 0])) == (None, 0) for gallery in galleries)
    pipeline.set_object_model("untrained")
    assert pipeline.process(frame).items == []


def test_forget_delete_all_refreshes_only_words_still_in_use(teaching_pipeline, sharp_picture):
    from zen_glasses.perception.teaching import Capture

    pipeline, detector = teaching_pipeline
    for id_, kind in ((1, "bottle"), (2, "bottle"), (3, "bag"), (4, "keys")):
        pipeline.add_item(id_, f"Item {id_}", kind, [sharp_picture])
    capture = Capture(lambda: 0)
    pipeline.start_capture(capture, None, "keys", None)
    pipeline.process(sharp_picture)
    assert detector.prompts == ["bag", "bottle", "keys"]

    pipeline.forget(1)
    pipeline.forget(3)
    pipeline.forget(4)
    pipeline.refresh_prompts()
    assert detector.prompts == ["bottle", "keys"]

    capture.cancelled.set()
    pipeline.refresh_prompts()
    assert detector.prompts == ["bottle"]
    pipeline.forget(None)
    pipeline.refresh_prompts()
    assert detector.prompts == []


def test_forget_delete_all_failed_prompt_refresh_logs_type_and_retries_on_next_picture(
    pipeline_setup, frame, caplog, monkeypatch
):
    pipeline, detector, _ = pipeline_setup
    teach(pipeline, frame)
    pipeline.process(frame)
    pipeline.forget(1)
    old_set_prompts = detector.set_prompts
    attempted = []

    def fail_once(prompts):
        attempted.append(prompts)
        if len(attempted) == 1:
            raise ValueError("private detector words")
        old_set_prompts(prompts)

    monkeypatch.setattr(detector, "set_prompts", fail_once)
    pipeline.refresh_prompts()
    assert attempted == [[]]
    assert "ValueError" in caplog.text and "private detector words" not in caplog.text
    assert pipeline.process(frame).items == []
    assert attempted == [[], []] and detector.prompts[-1] == []
    assert len(detector.calls) == 1


def test_forget_delete_all_refresh_works_without_a_loaded_detector():
    from zen_glasses.perception.pipeline import PerceptionPipeline

    pipeline = PerceptionPipeline(None, {})
    pipeline.forget(None)
    pipeline.refresh_prompts()
