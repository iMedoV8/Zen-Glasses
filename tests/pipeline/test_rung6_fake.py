import csv
import json
import socket

import numpy as np
import pytest
import torch
import yaml
from PIL import Image

from zen_glasses.common import ROOT, embed_images, load_config
from zen_glasses.models.embedding import load_trained
from zen_glasses.train.runner import train


def _fake_config(tmp_path, monkeypatch, *, model=None, training=None):
    monkeypatch.setenv("ZEN_DEVICE", "cpu")

    def reject_connection(*args, **kwargs):
        raise AssertionError("Fake rung 6 must run without the network")

    monkeypatch.setattr(socket.socket, "connect", reject_connection)
    raw = yaml.safe_load((ROOT / "configs/fake_rung4.yaml").read_text())
    raw.pop("search", None)
    raw["data_dir"] = str(tmp_path)
    raw["objects"] = raw["objects"][:2]
    raw["image_size"] = 32
    raw["training"].update(
        {"batch": {"p": 2, "k": 2}, "epochs": 2, "batches_per_epoch": 2}, **(training or {})
    )
    raw["model"].update(model or {})
    path = tmp_path / "config.yaml"
    path.write_text(yaml.safe_dump(raw))
    cfg = load_config(path)

    rng = np.random.default_rng(0)
    for session in (*cfg["splits"]["train"], *cfg["splits"]["val"]):
        for obj in cfg["objects"]:
            folder = tmp_path / "crops" / session / obj["id"]
            folder.mkdir(parents=True)
            for image in range(2):
                pixels = rng.integers(0, 256, size=(32, 32, 3), dtype=np.uint8)
                Image.fromarray(pixels).save(folder / f"{image}.png")
    return cfg


def _records(run_dir):
    metadata = json.loads((run_dir / "metadata.json").read_text())
    with (run_dir / "log.csv").open(newline="") as log:
        rows = list(csv.DictReader(log))
    return metadata, rows


@pytest.mark.parametrize(
    ("model", "training"),
    [
        ({"unfreeze_blocks": 0, "lora": {"rank": 4, "alpha": 8}}, {}),
        ({"unfreeze_blocks": "all"}, {"llrd": 0.8}),
    ],
    ids=["lora", "full_llrd"],
)
def test_train_ladder_rung6_fake_records_size_and_time(tmp_path, monkeypatch, model, training):
    cfg = _fake_config(tmp_path, monkeypatch, model=model, training=training)
    run_dir = train(cfg, tmp_path / "run")

    metadata, rows = _records(run_dir)
    if "lora" in model:
        assert 0 < metadata["trainable_params"] < metadata["total_params"]
    else:
        assert metadata["trainable_params"] == metadata["total_params"]
    assert metadata["train_seconds"] > 0
    assert all(float(row["epoch_seconds"]) > 0 for row in rows[1:])


def test_lora_checkpoint_reloads_with_identical_fingerprints(tmp_path, monkeypatch):
    cfg = _fake_config(tmp_path, monkeypatch, model={"unfreeze_blocks": 0, "lora": {"rank": 4, "alpha": 8}})
    run_dir = train(cfg, tmp_path / "run")

    model, ckpt = load_trained(run_dir, torch.device("cpu"))
    assert ckpt["lora"] == {"rank": 4, "alpha": 8}
    paths = sorted((tmp_path / "crops").rglob("*.png"))[:3]
    first = embed_images(model, paths, 32, torch.device("cpu"))
    again, _ = load_trained(run_dir, torch.device("cpu"))
    np.testing.assert_allclose(embed_images(again, paths, 32, torch.device("cpu")), first)
    assert any(name.endswith(".lora_b") for name in ckpt["state_dict"])
