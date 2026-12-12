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


def everyday_pipeline():
    from zen_glasses.perception.matcher import ObjectMatcher
    from zen_glasses.perception.pipeline import PerceptionPipeline

    class EverydayDetector:
        prompts = ()
        detections = ()

        def set_prompts(self, prompts):
            self.prompts = prompts

        def detect(self, frame):
            return [
                {"box": box, "prompt": kind, "conf": score}
                for kind, box, score in self.detections
                if kind in self.prompts
            ]

    class CountingEmbedder(ColourEmbedder):
        calls = 0

        def embed(self, crops):
            self.calls += 1
            return super().embed(crops)

    detector = EverydayDetector()
    embedder = CountingEmbedder("zen-ft")
    model = ObjectMatcher(embedder, 0.8, "us", "cpu", "item-key")
    pipeline = PerceptionPipeline(detector, {"trained": model}, everyday_kinds=("cup", "bottle"))
    return pipeline, detector, embedder


def test_mine_find_objects_everyday_kind_without_teaching_keeps_its_track(frame):
    pipeline, detector, _ = everyday_pipeline()
    detector.detections = [("cup", (0, 0, 10, 10), 0.8)]

    (first,) = pipeline.process(frame).items
    (second,) = pipeline.process(frame).items

    assert detector.prompts == ["bottle", "cup"]
    assert (first.kind, first.everyday, first.entity_id, first.label) == ("cup", True, None, None)
    assert first.confidence == 0.8
    assert first.track_id == second.track_id


def test_mine_find_objects_everyday_cutoff_includes_equal_score(frame):
    pipeline, detector, _ = everyday_pipeline()
    detector.detections = [("cup", (0, 0, 10, 10), 0.29), ("bottle", (10, 0, 20, 10), 0.3)]

    (item,) = pipeline.process(frame).items

    assert (item.kind, item.everyday, item.confidence) == ("bottle", True, 0.3)


def test_mine_find_objects_everyday_detections_skip_the_embedder(frame):
    pipeline, detector, embedder = everyday_pipeline()
    detector.detections = [("cup", (0, 0, 10, 10), 0.8), ("bottle", (10, 0, 20, 10), 0.9)]

    assert len(pipeline.process(frame).items) == 2
    assert embedder.calls == 0


def test_mine_find_objects_taught_kind_matches_in_merged_prompts(frame):
    pipeline, detector, _ = everyday_pipeline()
    teach(pipeline, frame)
    teach(pipeline, frame, 2, "My bag", "bag")
    detector.detections = [("bottle", (0, 0, 10, 10), 0.2), ("cup", (10, 0, 20, 10), 0.9)]

    results = [pipeline.process(frame).items for _ in range(3)]

    assert detector.prompts == ["bag", "bottle", "cup"]
    assert [items[0].entity_id for items in results] == [None, None, 1]
    bottle, cup = results[-1]
    assert (bottle.kind, bottle.everyday, bottle.label, bottle.confidence) == (
        "bottle",
        False,
        "Ahmed's bottle",
        1.0,
    )
    assert cup.everyday and cup.entity_id is None


def test_mine_find_objects_capture_prefers_its_everyday_kind(sharp_picture):
    from zen_glasses.perception.teaching import Capture

    pipeline, detector, embedder = everyday_pipeline()
    capture = Capture(lambda: 0)
    pipeline.start_capture(capture, None, "cup", None)
    target = (20, 20, 120, 120)
    detector.detections = [
        ("bottle", target, 0.9),
        ("cup", target, 0.2),
        ("bottle", (130, 20, 230, 120), 0.8),
    ]

    result = pipeline.process(sharp_picture)

    assert detector.prompts == ["bottle", "cup"]
    assert [(item.kind, item.everyday) for item in result.items] == [("cup", False), ("bottle", True)]
    assert result.teaching.example is not None and result.teaching.error is None
    assert capture.box == target and embedder.calls == 1
    detector.detections = [("bottle", target, 0.9)]
    skipped = pipeline.process(sharp_picture).teaching
    assert skipped.hint == "lost" and skipped.example is None and skipped.error is None
    assert embedder.calls == 1


def test_mine_find_objects_everyday_prompts_survive_forget_and_clear_capture(frame):
    from zen_glasses.perception.teaching import Capture

    pipeline, detector, _ = everyday_pipeline()
    teach(pipeline, frame)
    teach(pipeline, frame, 2, "My bag", "bag")
    capture = Capture(lambda: 0)
    pipeline.start_capture(capture, None, "keys", None)
    pipeline.refresh_prompts()
    assert detector.prompts == ["bag", "bottle", "cup", "keys"]

    pipeline.forget(None)
    pipeline.refresh_prompts()
    assert detector.prompts == ["bottle", "cup", "keys"]

    pipeline.clear_capture(capture)
    assert detector.prompts == ["bottle", "cup"]
    detector.detections = [("bottle", (0, 0, 10, 10), 0.8)]
    (item,) = pipeline.process(frame).items
    assert item.everyday and item.label is None and item.entity_id is None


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


def test_faces_name_if_sure_item_tracking_matches_for_the_whole_run(sharp_picture):
    from dataclasses import replace
    from threading import Event
    from types import SimpleNamespace

    from zen_glasses.perception.faces import Face
    from zen_glasses.perception.matcher import ObjectMatcher
    from zen_glasses.perception.pipeline import PerceptionPipeline
    from zen_glasses.perception.teaching import Capture, read_fingerprint
    from zen_glasses.perception.tracker import MAX_MISSED_FRAMES

    def make_pipeline():
        model = ObjectMatcher(ColourEmbedder("trained"), 0.8, "us", "cpu", "item-key")
        pipeline = PerceptionPipeline(FakeDetector(), {"trained": model})
        pipeline.add_item(1, "First bottle", "bottle", [np.full((8, 8, 3), [255, 0, 0], np.uint8)])
        return pipeline

    off, on = make_pipeline(), make_pipeline()
    face = Face((100, 100, 120, 120), ((110, 110),) * 5, 0.9)
    pictures_with_faces = []
    face_vector = np.eye(128)[0]

    def find(picture):
        pictures_with_faces.append(picture)
        return (face,)

    on.enable_faces(
        SimpleNamespace(model_key="face-key", find=find, fingerprint=lambda *_: face_vector), 0.363
    )
    on.add_person(10, "Made-up person", [face_vector])
    connection = Event()
    off.reset_tracks(connection)
    on.reset_tracks(connection)
    picture = sharp_picture.copy()
    first, later = (0, 0, 96, 96), (112, 0, 208, 96)
    picture[20:60, 20:60] = [0, 0, 255]
    picture[20:60, 145:175] = [255, 0, 0]

    ids_on, ids_off = {}, {}
    item_ids, face_ids = set(), set()
    time = 0

    def compare(boxes, captures=None):
        nonlocal time
        time += 1
        for pipeline in (off, on):
            pipeline.detector.boxes = boxes
        plain = off.process(picture, arrived_at=time)
        enabled = on.process(picture, arrived_at=time)
        assert len(pictures_with_faces) == time and pictures_with_faces[-1] is picture
        assert plain.people == []
        assert (plain.model_name, plain.trained_by) == (enabled.model_name, enabled.trained_by)
        for a, b in zip(plain.items, enabled.items, strict=True):
            assert a == replace(b, track_id=a.track_id)
            assert ids_on.setdefault(a.track_id, b.track_id) == b.track_id
            assert ids_off.setdefault(b.track_id, a.track_id) == a.track_id
            item_ids.add(b.track_id)
        face_ids.update(person.track_id for person in enabled.people)
        assert item_ids.isdisjoint(face_ids)
        if captures is None:
            assert plain.teaching is None and enabled.teaching is None
        else:
            assert plain.teaching.capture is captures[0] and enabled.teaching.capture is captures[1]
            assert (plain.teaching.example, plain.teaching.error) == (
                enabled.teaching.example,
                enabled.teaching.error,
            )
        return plain, enabled

    plain, enabled = compare([first])
    assert plain.items[0].track_id == enabled.items[0].track_id == 1
    face_id = enabled.people[0].track_id
    plain, enabled = compare([first, later])
    assert plain.items[1].track_id != enabled.items[1].track_id
    initial_item_id = enabled.items[0].track_id
    with pytest.raises(ValueError, match="latest picture"):
        on.start_capture(Capture(lambda: 0), connection, None, face_id)
    captures = Capture(lambda: 0), Capture(lambda: 0)
    for pipeline, result, capture in zip((off, on), (plain, enabled), captures, strict=True):
        pipeline.start_capture(capture, connection, None, result.items[1].track_id)
        assert (capture.track_id, capture.kind, capture.box) == (result.items[1].track_id, "bottle", later)

    plain, enabled = compare([later], captures)
    for pipeline, result, capture in zip((off, on), (plain, enabled), captures, strict=True):
        assert result.teaching.error is None
        _, blobs = result.teaching.example
        vector = read_fingerprint(blobs["item-key"][1], 2)
        prepared = pipeline.prepare_item("Second bottle", "bottle", {"item-key": np.stack([vector])})
        prepared.bind(2)
        pipeline.publish_item(prepared)
        pipeline.clear_capture(capture)

    _, enabled = compare([first, later])
    assert enabled.items[0].track_id == initial_item_id
    for _ in range(MAX_MISSED_FRAMES + 1):
        _, enabled = compare([later])
    assert enabled.items[0].entity_id == 2
    _, enabled = compare([first, later])
    assert enabled.items[0].track_id != initial_item_id

    old_ids = item_ids | face_ids
    for pipeline in (off, on):
        pipeline.reset_tracks()
    ids_on.clear()
    ids_off.clear()
    for _ in range(3):
        _, enabled = compare([first, later])
        assert old_ids.isdisjoint(detection.track_id for detection in [*enabled.items, *enabled.people])
    assert [item.entity_id for item in enabled.items] == [1, 2]


def test_faces_name_if_sure_resets_both_trackers_and_keeps_people_on_item_switch(pipeline_setup, frame):
    from types import SimpleNamespace

    from zen_glasses.perception.faces import Face

    pipeline, _, _ = pipeline_setup
    teach(pipeline, frame)
    face = Face((12, 0, 20, 10), ((15, 5),) * 5, 0.9)
    vector = np.eye(128)[0]
    pipeline.enable_faces(
        SimpleNamespace(model_key="face-key", find=lambda _: (face,), fingerprint=lambda *_: vector), 0.363
    )
    pipeline.add_person(10, "Made-up person", [vector])
    for time in (1, 2, 3):
        ready = pipeline.process(frame, arrived_at=time)
    (person,) = ready.people
    assert person.entity_id == 10 and ready.items[0].entity_id == 1
    assert set(pipeline._latest) == {ready.items[0].track_id}
    assert pipeline.faces.latest == {person.track_id: face.box}

    pipeline.set_object_model("untrained")
    switched = pipeline.process(frame, arrived_at=4)
    assert switched.people == [person]
    assert switched.items[0].entity_id is None

    pipeline.reset_tracks()
    assert pipeline._latest == pipeline.faces.latest == {}
    reset = pipeline.process(frame, arrived_at=5)
    assert reset.people[0].entity_id is None and reset.items[0].entity_id is None
    assert min(reset.people[0].track_id, reset.items[0].track_id) > person.track_id


def test_forget_delete_all_faces_clears_gallery_and_keeps_other_person(pipeline_setup, frame):
    from types import SimpleNamespace

    from zen_glasses.perception.faces import Face

    pipeline, _, _ = pipeline_setup
    teach(pipeline, frame)
    detections = [Face((x, 0, x + 6, 10), ((x, 5),) * 5, 0.9) for x in (0, 10)]
    vectors = dict(zip(detections, np.eye(128)[:2], strict=True))
    pipeline.enable_faces(
        SimpleNamespace(
            model_key="face-key", find=lambda _: tuple(detections), fingerprint=lambda _, face: vectors[face]
        ),
        0.363,
    )
    for id_, vector in enumerate(vectors.values(), 10):
        pipeline.add_person(id_, f"Made-up person {id_}", [vector])
    for time in (1, 2, 3):
        ready = pipeline.process(frame, arrived_at=time)
    forgotten, kept = ready.people
    assert (forgotten.entity_id, kept.entity_id) == (10, 11)

    pipeline.forget(10)
    assert pipeline.faces.latest == pipeline._latest == {}
    assert pipeline.faces.gallery.best_match(vectors[detections[0]], {10}) == (None, 0)
    assert pipeline.faces.names == {11: "Made-up person 11"}
    assert pipeline.faces.tracker.confirmed_since(forgotten.track_id) is None
    after = pipeline.process(frame, arrived_at=4)
    assert after.people[0].entity_id is None and after.people[1] == kept
    assert after.items == ready.items

    pipeline.forget(None)
    assert pipeline.faces.latest == pipeline._latest == {}
    assert pipeline.faces.names == {}
    assert pipeline.faces.gallery.best_match(vectors[detections[1]]) == (None, 0)
    after = pipeline.process(frame, arrived_at=5)
    assert after.items == [] and all(person.entity_id is None for person in after.people)
    assert min(person.track_id for person in after.people) > kept.track_id


@pytest.mark.parametrize("missing", ["detector", "active_slot"])
def test_faces_strangers_unknown_still_requires_item_recognition(pipeline_setup, frame, missing):
    from types import SimpleNamespace

    from zen_glasses.perception.pipeline import ModelNotReady

    pipeline, _, _ = pipeline_setup
    pipeline.enable_faces(
        SimpleNamespace(find=lambda _: pytest.fail("Faces ran without object recognition")), 0.363
    )
    setattr(pipeline, missing, None)
    with pytest.raises(ModelNotReady):
        pipeline.process(frame)


def test_faces_strangers_unknown_video_search_builds_an_item_only_pipeline(pipeline_setup, frame):
    from types import SimpleNamespace

    from zen_glasses.video.models import VideoModels

    pipeline, detector, models = pipeline_setup
    models["trained"].model_key = "item-key"
    store = SimpleNamespace(
        items_with_examples=lambda: [SimpleNamespace(id=1, name="Bottle", kind="bottle")],
        example_rows=lambda _: [
            {"model_key": "item-key", "fingerprint": np.array([1, 0], dtype="<f4").tobytes()}
        ],
    )
    video = VideoModels(detector, models).try_pipeline(store, teaching_busy=lambda: False)
    assert video is not pipeline and video.faces is None
    for _ in range(3):
        result = video.process(frame)
    assert result.people == [] and result.items[0].entity_id == 1


def test_mine_name_only_if_sure_side_by_side_margin_holds_ambiguous_pair():
    from zen_glasses.perception.matcher import ObjectMatcher
    from zen_glasses.perception.pipeline import PerceptionPipeline

    detector = FakeDetector()
    model = ObjectMatcher(ColourEmbedder("zen-ft"), 0.8, "us", "cpu")
    pipeline = PerceptionPipeline(detector, {"trained": model}, match_top_k=3, match_margin=0.05)
    pipeline.add_item(1, "Blue bottle", "bottle", [np.full((10, 10, 3), [255, 0, 0], dtype=np.uint8)] * 3)

    picture = np.zeros((20, 40, 3), dtype=np.uint8)
    picture[0:10, 0:10] = [70, 0, 245]  # Cosine ~0.9615 with [1, 0].
    picture[0:10, 20:30] = [95, 0, 235]  # Cosine ~0.9270 with [1, 0] (gap ~0.0345 < 0.05).
    detector.boxes = [(0, 0, 10, 10), (20, 0, 30, 10)]

    for _ in range(3):
        result = pipeline.process(picture)
    assert [item.entity_id for item in result.items] == [None, None]

    # Separate the second bottle clearly (cosine ~0.8229 -> gap ~0.1386 >= 0.05).
    picture[0:10, 20:30] = [145, 0, 210]
    for _ in range(3):
        result = pipeline.process(picture)
    assert [item.entity_id for item in result.items] == [1, None]


def test_mine_name_only_if_sure_pipeline_uses_top_k_mean_across_views():
    from zen_glasses.perception.matcher import ObjectMatcher
    from zen_glasses.perception.pipeline import PerceptionPipeline

    detector = FakeDetector()
    model = ObjectMatcher(ColourEmbedder("zen-ft"), 0.8, "us", "cpu")
    pipeline = PerceptionPipeline(detector, {"trained": model}, match_top_k=3, match_margin=0.05)
    views = [
        np.full((10, 10, 3), [255, 0, 0], dtype=np.uint8),
        np.full((10, 10, 3), [0, 0, 255], dtype=np.uint8),
        np.full((10, 10, 3), [0, 0, 255], dtype=np.uint8),
        np.full((10, 10, 3), [0, 0, 255], dtype=np.uint8),
    ]
    pipeline.add_item(1, "Blue bottle", "bottle", views)
    detector.boxes = [(0, 0, 10, 10)]

    lookalike = np.zeros((10, 10, 3), dtype=np.uint8)
    lookalike[:, :] = [0, 0, 255]  # RGB [255, 0, 0] matches only 1 of 4 views -> top-3 mean = 1/3.
    for _ in range(3):
        result = pipeline.process(lookalike)
    assert result.items[0].entity_id is None
    assert result.items[0].confidence == pytest.approx(1 / 3)

    real_item = np.zeros((10, 10, 3), dtype=np.uint8)
    real_item[:, :] = [255, 0, 0]  # RGB [0, 0, 255] matches 3 of 4 views -> top-3 mean = 1.0.
    for _ in range(3):
        result = pipeline.process(real_item)
    assert result.items[0].entity_id == 1
    assert result.items[0].confidence == pytest.approx(1.0)
