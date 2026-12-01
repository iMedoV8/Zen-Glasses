import builtins
import os
import sys
from hashlib import sha256
from types import ModuleType, SimpleNamespace

import pytest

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
    clip.clip = SimpleNamespace(_download=reject_download)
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

        def set_classes(self, prompts):
            assert clip.clip._download(detect.CLIP_URL, str(utils.WEIGHTS_DIR / "clip")) == str(clip_path)
            self.prompts.append(prompts)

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
    assert detector.model.prompts == [["bottle"], ["bag", "bottle"]]
    detector_assets.unlink()
    with pytest.raises(FileNotFoundError, match="ViT-B-32.pt"):
        detector.set_prompts(["watch"])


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
    assert detector.model.prompts == [["object"]]
    assert detector.prompts == []
    assert detector.detect(picture) == [] and not calls

    detector.set_prompts(["object"])
    assert detector.prompts == ["object"]
    assert detector.detect(picture) == [{"box": (0, 0, 4, 4), "conf": 0.9, "prompt": "object"}]
    detector.set_prompts(["bottle"])
    detector.set_prompts([])
    assert detector.model.prompts[-2:] == [["bottle"], ["object"]]
    assert detector.prompts == []
    assert detector.detect(picture) == [] and len(calls) == 1
