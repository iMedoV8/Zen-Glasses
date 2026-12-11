import json
import runpy
from pathlib import Path

import numpy as np
import pytest
import torch
from PIL import Image
from sklearn.decomposition import PCA
from torch import nn

SCRIPT = Path(__file__).resolve().parents[1] / "presentation/tools/export_fingerprints.py"


@pytest.fixture
def exporter():
    return runpy.run_path(str(SCRIPT))


@pytest.fixture
def split(tmp_path):
    data_dir = tmp_path / "pictures"
    split_dir = tmp_path / "splits"
    split_dir.mkdir()
    (split_dir / "sessions.json").write_text('{"check": ["s9"]}', encoding="utf-8")
    paths = []
    for group in range(5):
        for frame in range(3):
            relative = Path(f"s9/o{group + 21}/validation-{frame}.png")
            picture = data_dir / relative
            picture.parent.mkdir(parents=True, exist_ok=True)
            Image.new("RGB", (2, 2), (20 * group, 30 * frame, group * frame)).save(picture)
            paths.append(relative.as_posix())
    (split_dir / "check.txt").write_text("\n".join(reversed(paths)) + "\n", encoding="utf-8")
    for name, session in (("test", "s3"), ("teach", "s11")):
        relative = f"{session}/o21/protected.png"
        picture = data_dir / relative
        picture.parent.mkdir(parents=True)
        Image.new("RGB", (2, 2)).save(picture)
        (split_dir / f"{name}.txt").write_text(relative + "\n", encoding="utf-8")
    return split_dir, data_dir


@pytest.fixture
def reads(monkeypatch):
    seen = []
    original = Path.open

    def track_open(path, *args, **kwargs):
        seen.append(path.name)
        assert path.name not in {"test.txt", "teach.txt"}
        return original(path, *args, **kwargs)

    monkeypatch.setattr(Path, "open", track_open)
    return seen


@pytest.mark.parametrize("relative", ["s3/o21/protected.png", "s11/o21/protected.png"])
def test_train_learning_animation_refuses_non_check_pictures(exporter, split, reads, relative):
    split_dir, data_dir = split
    (split_dir / "check.txt").write_text(relative + "\n", encoding="utf-8")
    with pytest.raises(ValueError, match="session"):
        exporter["select_pictures"](split_dir, data_dir, per_object=2)
    assert "sessions.json" in reads and "check.txt" in reads


def test_train_learning_animation_checks_recorded_sessions(exporter, split, reads):
    split_dir, data_dir = split
    (split_dir / "sessions.json").write_text('{"check": ["s8"]}', encoding="utf-8")
    with pytest.raises(ValueError, match="session"):
        exporter["select_pictures"](split_dir, data_dir, per_object=2)


def test_train_learning_animation_fits_one_stacked_map(exporter):
    rng = np.random.default_rng(0)
    states = [rng.normal(size=(8, 5)), rng.normal(size=(8, 5))]
    states = [state / np.linalg.norm(state, axis=1, keepdims=True) for state in states]
    combined = PCA(n_components=3, random_state=0).fit_transform(np.concatenate(states))
    combined -= combined.mean(axis=0)
    combined /= np.abs(combined).max() + 1e-9
    actual = exporter["fit_map"](states)
    assert np.asarray(actual).shape == (2, 8, 3)
    np.testing.assert_allclose(np.concatenate(actual), combined, atol=1e-8)


def test_train_learning_animation_procrustes_preserves_shape(exporter):
    rng = np.random.default_rng(0)
    state = rng.normal(size=(8, 3))
    transform, _ = np.linalg.qr(rng.normal(size=(3, 3)))
    transform[:, 0] *= -1
    reference = 2.5 * (state @ transform) + [1.0, 2.0, 3.0]
    align = exporter["align_to_reference"]
    np.testing.assert_allclose(align(state, reference), reference - reference.mean(axis=0), atol=1e-10)

    # Even when the clouds have different shapes, alignment may only change the overall size.
    reference[0] += 4
    aligned = align(state, reference)
    before = np.linalg.norm(state[:, None] - state[None, :], axis=2)
    after = np.linalg.norm(aligned[:, None] - aligned[None, :], axis=2)
    np.testing.assert_allclose(after / after.max(), before / before.max(), atol=1e-10)


def stand_in(device, rung_paths):
    with torch.random.fork_rng(devices=[]):
        torch.manual_seed(12)
        pretrained = nn.Sequential(nn.Flatten(), nn.Linear(12, 384)).to(device).eval()
        yield "pretrained", "Pretrained DINOv3-small", "pretrained", pretrained, 2
        trained = nn.Sequential()
        trained.add_module("backbone", nn.Sequential(nn.Flatten(), nn.Linear(12, 384)))
        trained.add_module("head", nn.Linear(384, 128))
        yield "rung6", "Rung 6 winner", "trained by us", trained.to(device).eval(), 2


def test_train_learning_animation_uses_mixed_recognition_dimensions(exporter, split, reads, tmp_path):
    split_dir, data_dir = split
    out = tmp_path / "fingerprints.js"
    export = exporter["export_fingerprints"]
    args = {"split_dir": split_dir, "data_dir": data_dir, "per_object": 2, "model_loader": stand_in}
    used = export(out, "cpu", **args)
    first = out.read_bytes()
    pictured = exporter["select_pictures"](split_dir, data_dir, per_object=2)
    labels, paths = zip(*pictured, strict=True)
    snapshots = {
        f"epoch_{index}": exporter["common"].embed_images(model, list(paths), size, "cpu")
        for index, (_, _, _, model, size) in enumerate(stand_in("cpu", ()))
    }
    assert [state.shape for state in snapshots.values()] == [(10, 384), (10, 128)]
    scores = exporter["separation_table"](snapshots, labels, dict.fromkeys(labels, "cans"))
    assert [state["separation"] for state in used["states"]] == [round(score["gap"], 6) for score in scores]
    assert used["fingerprint"] == (
        "the fingerprint each model uses for recognition (pretrained: 384 numbers; trained: 128 numbers)"
    )
    assert used["map"] == "3-D per model, rigidly aligned (Procrustes) to the pretrained map"
    assert np.asarray(used["points"]).shape == (10, 7)
    assert all(-1 <= value <= 1 for point in used["points"] for value in point[1:])
    export(out, "cpu", **args)
    assert out.read_bytes() == first


def test_train_learning_animation_exports_deterministic_js(exporter, split, reads, tmp_path):
    split_dir, data_dir = split

    out = tmp_path / "deck/data/fingerprints.js"

    def export():
        exporter["export_fingerprints"](
            out,
            "cpu",
            split_dir=split_dir,
            data_dir=data_dir,
            per_object=2,
            model_loader=stand_in,
            fingerprint="backbone",
        )
        return out.read_bytes()

    raw = export()
    prefix = b"window.ZEN_FINGERPRINTS = "
    assert raw.startswith(prefix) and raw.endswith(b";\n") and b"\r" not in raw
    data = json.loads(raw[len(prefix) : -2])
    assert list(data) == sorted(data)
    assert data["category"] == "cans"
    assert data["split"] == "core50_v1/check (validation sessions)"
    assert data["seed"] == 0
    assert data["fingerprint"] == "backbone output (384 numbers), before the projection head"
    assert data["map"] == "one 3-D map fitted over all models together"
    assert data["groups"] == [
        {"object": f"o{index + 21}", "role": "lookalike" if index else "yours"} for index in range(5)
    ]
    assert [state["key"] for state in data["states"]] == ["pretrained", "rung6"]
    assert [state["trained_by"] for state in data["states"]] == ["pretrained", "trained by us"]
    assert all(np.isfinite(state["separation"]) for state in data["states"])
    points = data["points"]
    assert [point[0] for point in points] == [group for group in range(5) for _ in range(2)]
    assert all(len(point) == 7 for point in points)
    assert all(-1 <= value <= 1 and value == round(value, 3) for point in points for value in point[1:])
    assert b".png" not in raw and b"s9/" not in raw
    assert "sessions.json" in reads and "check.txt" in reads

    check = split_dir / "check.txt"
    check.write_text("\n".join(reversed(check.read_text(encoding="utf-8").splitlines())), encoding="utf-8")
    assert export() == raw
