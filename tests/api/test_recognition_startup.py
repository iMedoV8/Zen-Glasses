from pathlib import Path
from types import SimpleNamespace

import pytest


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
