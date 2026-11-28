import csv
import json
import shutil
import socket

import numpy as np
import pytest
import torch
import yaml
from PIL import Image

from zen_glasses.common import ROOT, embed_images, load_config
from zen_glasses.export.package import export_trained, write_package
from zen_glasses.models.embedding import load_trained
from zen_glasses.models.package import load_package
from zen_glasses.train.runner import train


@pytest.fixture
def trained_run(tmp_path, monkeypatch):
    monkeypatch.setenv("ZEN_DEVICE", "cpu")

    def reject_connection(*args, **kwargs):
        raise AssertionError("Export tests must run without the network")

    monkeypatch.setattr(socket.socket, "connect", reject_connection)
    rng = np.random.default_rng(0)
    for session in ("s1", "s2", "s3"):
        for obj, shade in (("mug_a", 30), ("mug_b", 220)):  # a dark and a light item: easy to tell apart
            folder = tmp_path / "ours" / "crops" / session / obj
            folder.mkdir(parents=True)
            base = np.full((32, 32, 3), shade)
            for image in range(3):
                pixels = np.clip(base + rng.integers(-10, 10, size=base.shape), 0, 255).astype(np.uint8)
                Image.fromarray(pixels).save(folder / f"{image}.png")

    raw = yaml.safe_load((ROOT / "configs/fake_rung8.yaml").read_text())
    for key in ("init_from", "extra_val", "search"):
        raw.pop(key, None)
    raw.update(data_dir=str(tmp_path / "ours"), run_name=f"zen_{tmp_path.name}", image_size=32)
    raw["training"].update(batch={"p": 2, "k": 2}, epochs=2, batches_per_epoch=2, patience=None)
    path = tmp_path / "config.yaml"
    path.write_text(yaml.safe_dump(raw))
    cfg = load_config(path)
    cfg["run_dir"] = str(tmp_path / "run")
    train(cfg)
    return cfg


def _fake_baseline(tmp_path, cfg, recall):
    baseline = tmp_path / "rung1"
    baseline.mkdir()
    shutil.copy(f"{cfg['run_dir']}/metadata.json", baseline / "metadata.json")
    (baseline / "scores.json").write_text(json.dumps({"recall_at_1": recall}))
    return baseline


def test_zen_ft_round_trip_gives_identical_fingerprints(trained_run, tmp_path):
    out = export_trained(
        trained_run,
        name="zen-ft",
        baseline_run=_fake_baseline(tmp_path, trained_run, 0.0),
        out=tmp_path / "pkg",
    )

    embedder, manifest = load_package(out, torch.device("cpu"))
    assert manifest["trained_by"] == "us"
    assert manifest["kind"] == "embedding_model"
    assert manifest["dim"] == 16 and embedder.dim == 16
    assert manifest["threshold_rule"] == "max_f1_precision_0.95"
    assert set(manifest["validation"]) >= {"recall_at_1", "recall_at_5"}
    model, _ = load_trained(trained_run["run_dir"], torch.device("cpu"))
    paths = sorted((tmp_path / "ours" / "crops").rglob("*.png"))[:4]
    pictures = [np.asarray(Image.open(p).convert("RGB")) for p in paths]
    np.testing.assert_allclose(
        embedder.embed(pictures), embed_images(model, paths, 32, torch.device("cpu")), atol=1e-5
    )

    gallery = np.load(out / "gallery.npz")
    assert gallery["emb"].shape[1] == 16 and len(gallery["labels"]) == len(gallery["emb"])
    with (out / "threshold_table.csv").open(newline="") as table:
        assert sum(row["chosen"] == "True" for row in csv.DictReader(table)) == 1


def test_security_upload_checks_zen_ft_checksum(trained_run, tmp_path):
    out = export_trained(
        trained_run,
        name="zen-ft",
        baseline_run=_fake_baseline(tmp_path, trained_run, 0.0),
        out=tmp_path / "pkg",
    )
    weights = out / "model.safetensors"
    data = bytearray(weights.read_bytes())
    data[-1] ^= 0xFF
    weights.write_bytes(bytes(data))
    with pytest.raises(ValueError, match="checksum"):
        load_package(out, torch.device("cpu"))


def test_export_refuses_a_model_worse_than_rung1(trained_run, tmp_path):
    with pytest.raises(ValueError, match="rung 1"):
        export_trained(
            trained_run,
            name="zen-ft",
            baseline_run=_fake_baseline(tmp_path, trained_run, 1.01),
            out=tmp_path / "pkg",
        )


def test_export_refuses_a_baseline_on_another_validation_split(trained_run, tmp_path):
    baseline = _fake_baseline(tmp_path, trained_run, 0.0)
    metadata = json.loads((baseline / "metadata.json").read_text())
    metadata["splits"]["val"]["sha256"] = "0" * 64
    (baseline / "metadata.json").write_text(json.dumps(metadata))
    with pytest.raises(ValueError, match="validation split"):
        export_trained(trained_run, name="zen-ft", baseline_run=baseline, out=tmp_path / "pkg")


@pytest.mark.parametrize("name", ["../zen-ft", "zen/ft", "zen ft", ""])
def test_export_name_is_not_a_path(trained_run, tmp_path, name):
    with pytest.raises(ValueError, match="name"):
        export_trained(
            trained_run,
            name=name,
            baseline_run=_fake_baseline(tmp_path, trained_run, 0.0),
            out=tmp_path / "pkg",
        )


def test_a_task_102_frozen_package_still_loads(tmp_path):
    torch.manual_seed(0)
    from zen_glasses.models.backbones import build_backbone

    model = build_backbone("stand_in", False, 32)
    write_package(
        tmp_path / "frozen",
        name="stand_in-frozen",
        kind="stand_in",
        trained_by="random",
        model_state=model.state_dict(),
        dim=model.num_features,
        threshold=0.5,
        threshold_rule="p5_correct_val",
        source_run="runs/fake_rung1",
        image_size=32,
    )
    embedder, manifest = load_package(tmp_path / "frozen", torch.device("cpu"))
    assert embedder.dim == model.num_features and manifest["kind"] == "stand_in"
