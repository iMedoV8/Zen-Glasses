import builtins
import os
import sys
from copy import deepcopy
from hashlib import sha256
from threading import Event
from time import monotonic
from types import ModuleType, SimpleNamespace

import pytest
import torch

from zen_glasses.perception import detect


@pytest.mark.parametrize("changed", [False, True])
def test_security_upload_checks_detector_refuses_unverified_weights_before_import(
    tmp_path, monkeypatch, changed
):
    weights = tmp_path / "yolov8s-worldv2.pt"
    if changed:
        weights.write_bytes(b"unverified weights")
    monkeypatch.setattr(detect, "DETECTOR_WEIGHTS", weights)
    original_import = builtins.__import__

    def guarded_import(name, *args, **kwargs):
        if name.startswith("ultralytics"):
            pytest.fail("Imported Ultralytics before verifying the detector weights")
        return original_import(name, *args, **kwargs)

    monkeypatch.setattr(builtins, "__import__", guarded_import)
    with pytest.raises((FileNotFoundError, ValueError), match="yolov8s-worldv2.pt"):
        detect.Detector(["bottle"])


@pytest.fixture
def detector_assets(tmp_path, monkeypatch):
    downloads = ModuleType("ultralytics.utils.downloads")
    utils = ModuleType("ultralytics.utils")
    ultralytics = ModuleType("ultralytics")
    clip = ModuleType("clip")
    checked = tmp_path / "yolov8s-worldv2.pt"
    checked.write_bytes(b"verified detector")
    clip_path = tmp_path / "cache" / "clip" / "ViT-B-32.pt"
    clip_path.parent.mkdir(parents=True)
    yolo_digest = sha256(checked.read_bytes()).hexdigest()
    clip_digest = sha256(b"verified text model").hexdigest()
    monkeypatch.setattr(detect, "DETECTOR_WEIGHTS", checked)
    monkeypatch.setattr(detect, "DETECTOR_SHA256", yolo_digest, raising=False)
    monkeypatch.setattr(detect, "CLIP_SHA256", clip_digest, raising=False)
    monkeypatch.setattr(
        detect, "CLIP_URL", f"https://example.invalid/{clip_digest}/ViT-B-32.pt", raising=False
    )
    monkeypatch.setenv("YOLO_AUTOINSTALL", "true")
    monkeypatch.setenv("YOLO_OFFLINE", "false")

    def reject_download(*args, **kwargs):
        pytest.fail("Called a downloader")

    downloads.attempt_download_asset = reject_download
    loads, batches = [], []

    def encode(words):
        batches.append(list(words))
        clip.clip.on_encode(words)
        return torch.stack(
            [torch.nn.functional.one_hot(torch.tensor(ord(word[0]) % 512), 512).float() * 2 for word in words]
        )

    def load(path, *, device):
        assert path == str(clip_path) and device == "cpu"
        loads.append(path)
        return SimpleNamespace(encode_text=encode), None

    def tokenize(words, *, truncate=False):
        if any(len(word.encode()) > 77 for word in words):
            assert truncate, "Match Ultralytics and trim prompts past the CLIP context length."
        return words

    clip.clip = SimpleNamespace(
        _download=reject_download,
        load=load,
        tokenize=tokenize,
        loads=loads,
        batches=batches,
        on_encode=lambda _: None,
    )
    utils.AUTOINSTALL = True
    utils.checks = SimpleNamespace(AUTOINSTALL=True, ONLINE=True)
    utils.downloads = downloads
    utils.WEIGHTS_DIR = clip_path.parent.parent

    class World:
        def __init__(self, path):
            assert os.environ["YOLO_AUTOINSTALL"] == "false"
            assert os.environ["YOLO_OFFLINE"] == "true"
            assert not utils.AUTOINSTALL and not utils.checks.AUTOINSTALL
            assert downloads.attempt_download_asset(path) == str(checked)
            self.prompts = []
            self.model = SimpleNamespace(model=[SimpleNamespace(nc=0)], names={}, txt_feats=None)
            self.predictor = None

        def set_classes(self, prompts):
            assert clip.clip._download(detect.CLIP_URL, str(utils.WEIGHTS_DIR / "clip")) == str(clip_path)
            self.prompts.append(prompts)
            self.model.names = dict(enumerate(prompts))
            self.model.txt_feats = encode(prompts)[None]
            self.model.model[-1].nc = len(prompts)

        def predict(self, frame, **kwargs):
            if self.predictor is None:
                active = deepcopy(self.model)
                self.predictor = SimpleNamespace(
                    model=SimpleNamespace(
                        format="pt", backend=SimpleNamespace(model=active, names=active.names)
                    )
                )
            backend = self.predictor.model.backend
            active = backend.model
            words = list(backend.names.values())
            assert active.names == backend.names
            assert active.model[-1].nc == len(words)
            assert active.txt_feats.shape == (1, len(words), 512)
            assert active.txt_feats[0].argmax(dim=1).tolist() == [ord(word[0]) % 512 for word in words]
            boxes = SimpleNamespace(
                xyxy=torch.tensor([[15, 15, 100, 100]] * len(words)),
                conf=torch.ones(len(words)),
                cls=torch.arange(len(words)),
            )
            return [SimpleNamespace(boxes=boxes)]

    ultralytics.__version__ = "8.4.220"
    ultralytics.YOLOWorld = World
    for module in (ultralytics, utils, downloads, clip):
        monkeypatch.setitem(sys.modules, module.__name__, module)
    return clip_path


@pytest.mark.parametrize("changed", [False, True])
def test_security_upload_checks_missing_or_changed_clip_never_reaches_set_classes(detector_assets, changed):
    if changed:
        detector_assets.write_bytes(b"bad text model")
    with pytest.raises((FileNotFoundError, ValueError), match="ViT-B-32.pt"):
        detect.Detector(["bottle"])


def test_security_upload_checks_verified_cached_weights_bypass_downloaders(detector_assets):
    detector_assets.write_bytes(b"verified text model")
    detector = detect.Detector(["bottle", "bottle"])
    detector.set_prompts(["bottle"])
    detector.set_prompts(["bag", "bottle"])
    from clip import clip

    assert detector.model.model.names == {0: "bag", 1: "bottle"}
    assert clip.batches == [["object"], ["bottle"], ["bag"]]
    detector_assets.unlink()
    detector.set_prompts(["watch"])
    assert list(detector.model.model.names.values()) == ["watch"]
    assert clip.loads == [str(detector_assets)]


def test_forget_delete_all_empty_detector_words_are_hidden_but_real_object_works(
    detector_assets, monkeypatch
):
    import numpy as np

    detector_assets.write_bytes(b"verified text model")
    detector = detect.Detector([])
    calls = []

    def tensor(values):
        return SimpleNamespace(cpu=lambda: SimpleNamespace(numpy=lambda: np.array(values)))

    def predict(frame, **_kwargs):
        calls.append(frame)
        return [
            SimpleNamespace(
                boxes=SimpleNamespace(xyxy=tensor([[0, 0, 4, 4]]), conf=tensor([0.9]), cls=tensor([0]))
            )
        ]

    monkeypatch.setattr(detector.model, "predict", predict, raising=False)
    picture = np.zeros((4, 4, 3), dtype=np.uint8)
    assert detector.model.model.names == {0: "object"}
    assert detector.prompts == []
    assert detector.detect(picture) == [] and not calls

    detector.set_prompts(["object"])
    assert detector.prompts == ["object"]
    assert detector.detect(picture) == [{"box": (0, 0, 4, 4), "conf": 0.9, "prompt": "object"}]
    detector.set_prompts(["bottle"])
    assert detector.model.model.names == {0: "bottle"}
    detector.set_prompts([])
    assert detector.model.model.names == {0: "object"}
    assert detector.prompts == []
    assert detector.detect(picture) == [] and len(calls) == 1


def test_speed_4_fps_prompt_swap_keeps_predictor_and_loads_encoder_once(detector_assets):
    import numpy as np
    from clip import clip

    detector_assets.write_bytes(b"verified text model")
    detector = detect.Detector(["bottle"])
    frame = np.zeros((128, 128, 3), dtype=np.uint8)
    assert [box["prompt"] for box in detector.detect(frame)] == ["bottle"]
    predictor = detector.model.predictor

    detector.set_prompts(["cup", "bottle", "apple"])
    assert [box["prompt"] for box in detector.detect(frame)] == ["apple", "bottle", "cup"]
    detector.set_prompts(["bottle"])
    assert [box["prompt"] for box in detector.detect(frame)] == ["bottle"]
    detector.set_prompts(["Cup", "bottle"])
    assert [box["prompt"] for box in detector.detect(frame)] == ["Cup", "bottle"]
    assert detector.model.predictor is predictor
    assert clip.loads == [str(detector_assets)]
    assert [batch for batch in clip.batches if batch != ["object"]] == [["bottle"], ["apple", "cup"], ["Cup"]]


def test_speed_4_fps_blocked_prompt_encoding_keeps_frame_latency_and_cleanup_fast(
    detector_assets, teaching_pipeline, sharp_picture
):
    from concurrent.futures import ThreadPoolExecutor

    from clip import clip

    from zen_glasses.perception.pipeline import PerceptionPipeline
    from zen_glasses.perception.teaching import Capture

    detector_assets.write_bytes(b"verified text model")
    detector = detect.Detector(["bottle"])
    template, _ = teaching_pipeline
    pipeline = PerceptionPipeline(detector, template.models, everyday_kinds=("bottle",))
    pipeline.refresh_prompts()
    baseline = monotonic()
    assert [item.kind for item in pipeline.process(sharp_picture).items] == ["bottle"]
    baseline = monotonic() - baseline

    entered, release = Event(), Event()

    def slow(words):
        if "cup" in words:
            entered.set()
            assert release.wait(5)

    clip.on_encode = slow
    clock = [0.0]
    capture = Capture(lambda: clock[0])
    with ThreadPoolExecutor(max_workers=2) as frames:
        try:
            start = frames.submit(pipeline.start_capture, capture, None, "cup", None)
            start.result(timeout=0.5)
            before = monotonic()
            first = frames.submit(pipeline.process, sharp_picture)
            assert entered.wait(1)
            result = first.result(timeout=0.25)
            assert monotonic() - before < max(0.25, baseline * 5)
            assert result.teaching.hint == "preparing"
            assert [item.kind for item in result.items] == ["bottle"]
            clock[0] = 35
            assert pipeline.process(sharp_picture).teaching.hint == "preparing"
            capture.cancel_item()
            frames.submit(pipeline.clear_capture, capture).result(timeout=0.25)
            assert [item.kind for item in pipeline.process(sharp_picture).items] == ["bottle"]
            assert clip.batches.count(["cup"]) == 1
        finally:
            release.set()
    assert detector.prompts == ["bottle"]


def test_speed_4_fps_cancelled_encoding_is_discarded_before_retry(
    detector_assets, teaching_pipeline, sharp_picture, monkeypatch
):
    from concurrent.futures import ThreadPoolExecutor
    from threading import Thread

    from clip import clip

    from zen_glasses.perception import pipeline as perception
    from zen_glasses.perception.teaching import Capture

    detector_assets.write_bytes(b"verified text model")
    detector = detect.Detector(["bottle"])
    template, _ = teaching_pipeline
    pipeline = perception.PerceptionPipeline(detector, template.models, everyday_kinds=("bottle",))
    entered, release = Event(), Event()
    jobs = []

    def thread(**kwargs):
        worker = Thread(**kwargs)
        jobs.append(worker)
        return worker

    def block(words):
        if "cup" in words:
            entered.set()
            assert release.wait(5)

    monkeypatch.setattr(perception, "Thread", thread)
    clip.on_encode = block
    first = Capture(lambda: 0)
    with ThreadPoolExecutor() as frames:
        pipeline.start_capture(first, None, "cup", None)
        try:
            assert entered.wait(1)
            assert first.cancel_item()
            frames.submit(pipeline.clear_capture, first).result(timeout=0.25)
        finally:
            release.set()
        jobs[0].join(2)
        assert not jobs[0].is_alive()
        assert detector.prompts == ["bottle"]
        retry = Capture(lambda: 0)
        pipeline.start_capture(retry, None, "cup", None)
        jobs[-1].join(2)
        assert clip.batches.count(["cup"]) == 2
        assert set(detector.prompts) == {"bottle", "cup"}
        assert pipeline.process(sharp_picture).teaching.example is not None


def test_speed_4_fps_text_adapter_preserves_ultralytics_long_prompt_handling(detector_assets):
    detector_assets.write_bytes(b"verified text model")
    word = "箱" * 60
    detector = detect.Detector([word])
    assert detector.prompts == [word] and detector.model.model.names == {0: word}


def test_teach_start_encoder_failure_finishes_without_another_frame(
    detector_assets, teaching_pipeline, tmp_path, monkeypatch
):
    import asyncio
    from concurrent.futures import ThreadPoolExecutor
    from threading import Thread

    from clip import clip

    from zen_glasses.enrolment.items import ItemEnrolments
    from zen_glasses.memory.store import MemoryStore
    from zen_glasses.perception import pipeline as perception

    detector_assets.write_bytes(b"verified text model")
    detector = detect.Detector(["bottle"])
    template, _ = teaching_pipeline
    pipeline = perception.PerceptionPipeline(detector, template.models, everyday_kinds=("bottle",))

    def fail(words):
        if "cup" in words:
            raise RuntimeError("fake encoder failure")

    clip.on_encode = fail
    done = Event()

    def thread(*, target, **kwargs):
        def run():
            try:
                target()
            finally:
                done.set()

        return Thread(target=run, **kwargs)

    monkeypatch.setattr(perception, "Thread", thread)

    async def run(service):
        try:
            status = await service.start("My cup", "item")
            assert await asyncio.to_thread(done.wait, 2)
            final = service.get(status.id)
            assert (final.status, final.message) == (
                "failed",
                "I could not make examples for the item. Try again.",
            )
        finally:
            await service.close()
        assert detector.prompts == ["bottle"] and clip.batches.count(["cup"]) == 1

    with MemoryStore(tmp_path / "test-memory") as store, ThreadPoolExecutor() as executor:
        asyncio.run(run(ItemEnrolments(pipeline, store, executor.submit, clock=lambda: 0)))


def test_mine_name_only_if_sure_square_crop_letterboxes_tall_box_without_neighbor_bleed():
    import numpy as np

    frame = np.full((480, 640, 3), [10, 10, 10], dtype=np.uint8)
    frame[120:340, 200:260] = [0, 220, 0]  # Tall green bottle in BGR.
    frame[120:340, 275:335] = [0, 0, 255]  # Bright red neighbor 15 px away in BGR.

    crop = detect.square_crop(frame, (200, 120, 260, 340))
    assert crop.size == (256, 256)
    assert crop.mode == "RGB"
    rgb = np.asarray(crop)
    assert int(rgb[:, :, 0].max()) <= 125  # Zero red neighbor bleed (R=255) into the crop.
    np.testing.assert_array_equal(rgb[128, 128], [0, 220, 0])  # Green bottle centered.
    np.testing.assert_array_equal(rgb[128, 10], [124, 116, 104])  # Left ImageNet-mean grey bar.
    np.testing.assert_array_equal(rgb[128, 245], [124, 116, 104])  # Right ImageNet-mean grey bar.

    raw = detect.square_crop(frame, (200, 120, 260, 340), out_size=None)
    assert raw.height > raw.width * 2  # Unpadded tight crop for sharpness scoring.
    assert int(np.asarray(raw)[:, :, 0].max()) < 20  # Neither neighbor red nor letterbox grey.
