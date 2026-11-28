import csv
import socket

import numpy as np
import pytest
import torch
import yaml
from PIL import Image

from zen_glasses.common import ROOT, load_config
from zen_glasses.train import runner
from zen_glasses.train.runner import train


def _make_crops(root, sessions, objects, rng):
    for session in sessions:
        for obj in objects:
            folder = root / "crops" / session / obj
            folder.mkdir(parents=True, exist_ok=True)
            for image in range(2):
                pixels = rng.integers(0, 256, size=(32, 32, 3), dtype=np.uint8)
                Image.fromarray(pixels).save(folder / f"{image}.png")


def _config(tmp_path, monkeypatch, **changes):
    monkeypatch.setenv("ZEN_DEVICE", "cpu")

    def reject_connection(*args, **kwargs):
        raise AssertionError("Fake rung 7 must run without the network")

    monkeypatch.setattr(socket.socket, "connect", reject_connection)
    raw = yaml.safe_load((ROOT / "configs/fake_rung7.yaml").read_text())
    raw.pop("search", None)
    main, extra = tmp_path / "main", tmp_path / "extra"
    raw["data_dir"] = str(main)
    raw["objects"] = raw["objects"][:2]
    raw["image_size"] = 32
    raw["training"].update(batch={"p": 2, "k": 2}, epochs=2, batches_per_epoch=2, patience=None)
    raw["extra_val"] = {
        "name": "lookalikes_s3",
        "data_dir": str(extra),
        "splits": {"train": ["s1"], "val": ["s3"]},
        "eval_protocol": "gallery",
    }
    raw.update(changes)
    path = tmp_path / "config.yaml"
    path.write_text(yaml.safe_dump(raw))
    cfg = load_config(path)

    rng = np.random.default_rng(0)
    ids = [o["id"] for o in cfg["objects"]]
    _make_crops(main, (*cfg["splits"]["train"], *cfg["splits"]["val"]), ids, rng)
    _make_crops(extra, ("s1", "s3"), ["mug_a", "mug_b"], rng)
    return cfg


def test_train_ladder_rung7_fake_scores_the_extra_validation_set(tmp_path, monkeypatch):
    cfg = _config(tmp_path, monkeypatch)
    assert cfg["training"]["augment"] == "head_camera"
    run_dir = train(cfg, tmp_path / "run")

    with (run_dir / "log.csv").open(newline="") as log:
        rows = list(csv.DictReader(log))
    assert "extra_val_recall_at_1" in rows[0]
    assert all(0 <= float(row["extra_val_recall_at_1"]) <= 1 for row in rows)


def test_mean_selection_picks_the_best_mean(tmp_path, monkeypatch):
    cfg = _config(tmp_path, monkeypatch, selection="mean")
    cfg["training"]["epochs"] = 3
    main_scores = iter([0.5, 0.9, 0.5, 0.6])  # epoch 0, 1, 2, 3
    extra_scores = iter([0.5, 0.1, 0.9, 0.6])

    def fake_score(embed_fn, settings, splits, **kwargs):
        value = next(extra_scores) if settings.get("_extra") else next(main_scores)
        return {"recall_at_1": value, "recall_at_5": value, "queries": 1, "dropped": 0}

    monkeypatch.setattr(runner, "score_validation", fake_score)
    run_dir = train(cfg, tmp_path / "run")

    best = torch.load(run_dir / "best.pt", map_location="cpu", weights_only=True)
    # Means: epoch 1 = 0.5, epoch 2 = 0.7, epoch 3 = 0.6 -> epoch 2 wins (main alone would pick epoch 1).
    assert best["epoch"] == 2


def test_extra_validation_never_reads_a_test_split(tmp_path, monkeypatch):
    with pytest.raises(Exception, match="test"):
        _config(
            tmp_path,
            monkeypatch,
            extra_val={"name": "x", "data_dir": str(tmp_path), "splits": {"val": ["s4"]}},
        )
