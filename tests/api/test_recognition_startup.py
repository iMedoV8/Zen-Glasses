from pathlib import Path
from types import SimpleNamespace

import pytest


def test_mine_find_objects_startup_uses_configured_words_and_cutoff(monkeypatch):
    import numpy as np

    from zen_glasses.api import startup

    class Detector:
        def __init__(self, prompts):
            self.prompts = prompts

        def set_prompts(self, prompts):
            self.prompts = prompts

        def detect(self, frame):
            return [{"box": (0, 0, 8, 8), "prompt": kind, "conf": 0.6} for kind in self.prompts]

    monkeypatch.setattr(startup, "pick_device", lambda: "cpu")
    monkeypatch.setattr(
        startup.ObjectMatcher, "load", lambda *_: SimpleNamespace(name="fake", trained_by="us")
    )
    monkeypatch.setattr(startup, "Detector", Detector)

    pipeline = startup.load_recognition(everyday_kinds=("cup",), everyday_min_confidence=0.7)

    assert pipeline.process(np.zeros((8, 8, 3), dtype=np.uint8)).items == []
    assert pipeline.detector.prompts == ["cup"]


@pytest.mark.parametrize("detector_ready", [False, True])
def test_reliable_demo_twice_startup_uses_independent_local_model_slots(monkeypatch, detector_ready, capsys):
    from zen_glasses.api import startup

    loaded = []

    def load(folder, slot, device):
        loaded.append((folder, slot, device))
        if slot == "trained":
            raise ValueError("Bad package at a private path")
        return SimpleNamespace(name="dinov3-frozen", trained_by="pretrained")

    def detector(prompts):
        assert prompts == []
        if not detector_ready:
            raise FileNotFoundError("Missing text weights at a private path")
        return object()

    monkeypatch.setattr(startup, "pick_device", lambda: "cpu")
    monkeypatch.setattr(startup.ObjectMatcher, "load", load)
    monkeypatch.setattr(startup, "Detector", detector)

    pipeline = startup.load_recognition()
    assert loaded == [
        (startup.ROOT / Path("artifacts/zen-ft"), "trained", "cpu"),
        (startup.ROOT / Path("artifacts/dinov3-frozen"), "untrained", "cpu"),
    ]
    assert pipeline.active_slot == "untrained"
    assert set(pipeline.models) == {"untrained"}
    assert (pipeline.detector is not None) == detector_ready

    # The person at the laptop must see why something did not load, such as a checksum mismatch.
    shown = capsys.readouterr().out
    assert "trained object model not loaded: Bad package" in shown
    assert "untrained object model not loaded" not in shown
    assert ("object detector not loaded: Missing text weights" in shown) == (not detector_ready)


@pytest.mark.parametrize("missing", [None, "YuNet", "SFace"])
def test_faces_startup_loads_both_models_in_a_separate_step(monkeypatch, capsys, tmp_path, missing):
    from zen_glasses.api import startup
    from zen_glasses.perception.faces import FaceModels

    loaded = []
    models = SimpleNamespace(model_key="synthetic-face-key")

    def load(folder):
        loaded.append(folder)
        if missing is not None:
            raise ValueError(f"{missing} model could not be verified.")
        return models

    monkeypatch.setattr(FaceModels, "load", load)
    monkeypatch.setattr(startup, "ROOT", tmp_path)
    monkeypatch.setattr(startup, "pick_device", lambda: "cpu")
    monkeypatch.setattr(startup.ObjectMatcher, "load", lambda *_: object())
    monkeypatch.setattr(startup, "Detector", lambda _: object())

    pipeline = startup.load_recognition()
    assert loaded == [] and pipeline.faces is None
    detector, objects = pipeline.detector, pipeline.models.copy()

    startup.load_faces(pipeline, 0.67)
    assert loaded == [tmp_path / "artifacts"]
    assert pipeline.detector is detector and pipeline.models == objects
    terminal = capsys.readouterr().out
    if missing is None:
        assert pipeline.faces.models is models and pipeline.faces.threshold == 0.67
        assert terminal == ""
    else:
        assert pipeline.faces is None
        assert missing in terminal and "not loaded" in terminal


def test_mine_name_only_if_sure_startup_applies_trained_cutoff_and_matching_options(monkeypatch):
    from zen_glasses.api import startup

    def load(_folder, slot, _device):
        return SimpleNamespace(
            name="zen-ft" if slot == "trained" else "dinov3-frozen",
            trained_by="us" if slot == "trained" else "pretrained",
            threshold=0.6734 if slot == "trained" else 0.8268,
        )

    monkeypatch.setattr(startup, "pick_device", lambda: "cpu")
    monkeypatch.setattr(startup.ObjectMatcher, "load", load)
    monkeypatch.setattr(startup, "Detector", lambda _: object())

    pipeline = startup.load_recognition(trained_object_threshold=0.78, match_top_k=3, match_margin=0.05)
    assert pipeline.models["trained"].threshold == 0.78
    assert pipeline.models["untrained"].threshold == 0.8268
    assert pipeline._match_top_k == 3
    assert pipeline._match_margin == 0.05

    default_pipeline = startup.load_recognition(trained_object_threshold=None)
    assert default_pipeline.models["trained"].threshold == 0.6734
    assert default_pipeline.models["untrained"].threshold == 0.8268


def test_mine_name_only_if_sure_main_forwards_recognition_settings(tmp_path, monkeypatch):
    import uvicorn

    from zen_glasses.api import __main__ as brain
    from zen_glasses.api import startup

    cert = tmp_path / "brain.pem"
    key = tmp_path / "brain-key.pem"
    cert.touch()
    key.touch()
    monkeypatch.setenv("ZEN_SSL_CERTFILE", str(cert))
    monkeypatch.setenv("ZEN_SSL_KEYFILE", str(key))
    monkeypatch.setenv("ZEN_DATA_DIR", str(tmp_path / "data"))
    monkeypatch.setenv("ZEN_DETECTIONS", "real")
    monkeypatch.setenv("ZEN_TRAINED_OBJECT_THRESHOLD", "0.79")
    monkeypatch.setenv("ZEN_MATCH_TOP_K", "4")
    monkeypatch.setenv("ZEN_MATCH_MARGIN", "0.06")

    seen = {}

    def fake_load_recognition(**kwargs):
        seen.update(kwargs)
        return SimpleNamespace(models={}, detector=None, faces=None, active_slot=None)

    monkeypatch.setattr(startup, "load_recognition", fake_load_recognition)
    monkeypatch.setattr(startup, "load_faces", lambda *_: None)
    monkeypatch.setattr(brain, "_load_laptop_speech", lambda *_, **__: None)
    monkeypatch.setattr(uvicorn, "run", lambda *_, **__: None)

    brain.main()
    assert seen["trained_object_threshold"] == 0.79
    assert seen["match_top_k"] == 4
    assert seen["match_margin"] == 0.06
