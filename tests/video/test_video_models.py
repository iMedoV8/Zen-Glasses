from concurrent.futures import ThreadPoolExecutor
from threading import Event
from types import SimpleNamespace

import numpy as np
import pytest


class Boxes:
    def __init__(self, prompts):
        self.prompts = prompts
        self.set_words = lambda: None

    def set_prompts(self, prompts):
        self.set_words()
        self.prompts = prompts

    def detect(self, _frame):
        boxes = [(0, 0, 20, 20), (32, 32, 52, 52)]
        return [
            {"box": box, "prompt": prompt, "conf": 0.9}
            for box, prompt in zip(boxes, self.prompts, strict=False)
        ]


class Fingerprints:
    dim = 2

    def __init__(self, name):
        self.name = name
        self.batches = []
        self.prepare = lambda _crop: None

    def embed(self, crops):
        from zen_glasses.common import PICTURE_THREADS

        self.batches.append(len(crops))
        list(PICTURE_THREADS.map(self.prepare, crops))
        return np.tile([1, 0], (len(crops), 1))


class SavedItems:
    def __init__(self):
        self.rows = [
            {"model_key": key, "fingerprint": np.asarray([1, 0], dtype="<f4").tobytes()}
            for key in ("trained", "untrained")
        ]

    def items_with_examples(self):
        return [
            SimpleNamespace(id=1, name="item-1", kind="box"),
            SimpleNamespace(id=2, name="item-2", kind="cup"),
        ]

    def example_rows(self, _entity_id):
        return self.rows


@pytest.fixture
def loaders(monkeypatch):
    from zen_glasses.perception import detect
    from zen_glasses.perception.matcher import ObjectMatcher

    detectors = []
    models = []

    class FakeDetector(Boxes):
        def __init__(self, prompts):
            super().__init__(prompts)
            detectors.append(self)

    def model(cls, path, slot, device):
        trained_by = "us" if slot == "trained" else "pretrained"
        loaded = cls(Fingerprints(slot), 0.7, trained_by, device, slot)
        models.append((path, device, loaded))
        return loaded

    monkeypatch.setattr(detect, "Detector", FakeDetector)
    monkeypatch.setattr(ObjectMatcher, "load", classmethod(model))
    return detectors, models


def test_mine_name_only_if_sure_video_has_its_own_tracks(tmp_path, loaders):
    from zen_glasses.perception.matcher import ObjectMatcher
    from zen_glasses.perception.pipeline import PerceptionPipeline
    from zen_glasses.video.models import VideoModels

    detectors, loaded = loaders
    boxes = Boxes([])
    live_model = ObjectMatcher(Fingerprints("live"), 0.7, "us", "mps", "trained")
    live = PerceptionPipeline(boxes, {"trained": live_model})
    prepared = live.prepare_item("item-9", "box", {"trained": np.array([[1, 0]])})
    prepared.bind(9)
    live.publish_item(prepared)
    saved = SavedItems()
    saved.rows.append({"model_key": "trained", "fingerprint": b"invalid"})
    models = VideoModels.load(tmp_path, {"trained": "ours", "untrained": "frozen"})
    first = models.try_pipeline(saved, teaching_busy=lambda: False)
    assert first is not None
    assert first.detector is detectors[0] and first.detector is not live.detector
    assert first.models["trained"] is not live_model
    assert [(path, device) for path, device, _ in loaded] == [
        (tmp_path / "ours", "cpu"),
        (tmp_path / "frozen", "cpu"),
    ]
    assert first.models["trained"].trained_by == "us"
    assert first.models["untrained"].trained_by == "pretrained"

    frame = np.zeros((60, 60, 3), dtype=np.uint8)
    for index in range(3):
        result = first.process(frame, arrived_at=index / 4)
    assert [item.entity_id for item in result.items] == [1, 2]
    assert live.process(frame, arrived_at=0).items[0].entity_id is None
    assert first.models["trained"].gallery.best_match(np.array([1, 0]), {9}) == (None, 0.0)
    assert live_model.gallery.best_match(np.array([1, 0]), {1}) == (None, 0.0)

    saved.rows[:] = [{"model_key": "trained", "fingerprint": b"invalid"}]
    from zen_glasses.video.models import NoVideoItems

    with pytest.raises(NoVideoItems):
        models.try_pipeline(saved, teaching_busy=lambda: False)
    saved = SavedItems()
    second = models.try_pipeline(saved, teaching_busy=lambda: False)
    assert second is not None
    assert first is not second
    assert first.models["trained"].gallery is not second.models["trained"].gallery
    assert second.detector is first.detector
    assert len(detectors) == 1 and len(loaded) == 2
    assert [item.entity_id for item in second.process(frame, arrived_at=0).items] == [None, None]


def test_speed_4_fps_video_does_not_hold_live_resources(tmp_path, monkeypatch, loaders):
    from zen_glasses import common
    from zen_glasses.perception.detect import _LOAD_LOCK
    from zen_glasses.video.models import VideoModels

    _, loaded = loaders
    models = VideoModels.load(tmp_path, {"trained": "ours"})
    saved = SavedItems()
    with ThreadPoolExecutor(max_workers=2) as worker, ThreadPoolExecutor(max_workers=2) as pictures:
        monkeypatch.setattr(common, "PICTURE_THREADS", pictures)
        with models.word_guard:
            assert worker.submit(models.try_pipeline, saved, teaching_busy=lambda: False).result(2) is None
        assert models.try_pipeline(saved, teaching_busy=lambda: True) is None

        changing, release_words = Event(), Event()

        def change_words():
            changing.set()
            assert release_words.wait(3)

        models.detector.set_words = change_words
        attempt = worker.submit(models.try_pipeline, saved, teaching_busy=lambda: False)
        try:
            assert changing.wait(2)
            assert not models.word_guard.acquire(blocking=False)
        finally:
            release_words.set()
        pipeline = attempt.result(2)
        assert pipeline is not None

        preparing, release_crop = Event(), Event()
        embedder = loaded[0][2].embedder

        def prepare(_crop):
            preparing.set()
            assert release_crop.wait(3)

        embedder.prepare = prepare

        def reject_word_change():
            pytest.fail("Processing a video picture tried to set search words again.")

        models.detector.set_words = reject_word_change
        with _LOAD_LOCK:
            picture = worker.submit(pipeline.process, np.zeros((60, 60, 3), dtype=np.uint8), arrived_at=0)
            try:
                assert preparing.wait(2)
                assert pictures.submit(lambda: "live crop").result(2) == "live crop"
            finally:
                release_crop.set()
            assert len(picture.result(2).items) == 2
        assert embedder.batches == [1, 1]
