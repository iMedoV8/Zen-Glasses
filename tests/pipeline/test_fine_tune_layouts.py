import csv
import hashlib
import json
import socket
from pathlib import Path

import numpy as np
import pytest
import torch
import yaml
from PIL import Image

from zen_glasses.common import load_config
from zen_glasses.train import runner


@pytest.fixture
def fine_tune_config(tmp_path, monkeypatch):
    monkeypatch.setenv("ZEN_DEVICE", "cpu")

    def reject_connection(*args, **kwargs):
        raise AssertionError("Fine-tuning tests must run without the network")

    monkeypatch.setattr(socket.socket, "connect", reject_connection)

    def make_config(layout, protocol=None):
        cfg = {
            "data_dir": str(tmp_path),
            "run_name": "fine-tune-test",
            "rung": 0,
            "image_size": 32,
            "backbone": {"name": "stand_in", "pretrained": False},
            "model": {"unfreeze_blocks": 2, "embed_dim": 16},
            "training": {
                "loss": "triplet",
                "margin": 0.2,
                "miner": "batch_hard",
                "batch": {"p": 2, "k": 2},
                "batches_per_epoch": 1,
                "epochs": 2,
                "lr": {"head": 0.001, "backbone": 0.001},
                "weight_decay": 0.05,
                "seed": 0,
            },
            "splits": {},
        }
        if layout == "sessions":
            cfg["objects"] = [{"id": "1"}, {"id": "2"}]
        else:
            cfg["label_rule"] = "sop_product"
        if protocol is not None:
            cfg["eval_protocol"] = protocol

        rng = np.random.default_rng(0)
        for i, split in enumerate(("train", "val", "test")):
            relative_paths = []
            for label in ("1", "2"):
                for picture in range(4):
                    path = (
                        tmp_path / "crops" / split / label / f"{picture}.jpg"
                        if layout == "sessions"
                        else tmp_path / "chair_final" / f"{i + 1}{label}_{picture}.JPG"
                    )
                    path.parent.mkdir(parents=True, exist_ok=True)
                    pixels = rng.integers(0, 256, size=(32, 32, 3), dtype=np.uint8)
                    Image.fromarray(pixels).save(path)
                    relative_paths.append(path.relative_to(tmp_path).as_posix())

            if layout == "sessions":
                cfg["splits"][split] = [split]
            else:
                split_file = tmp_path / f"{split}.txt"
                split_file.write_text("\n".join(relative_paths) + "\n")
                cfg["splits"][split] = str(split_file)

        config_file = tmp_path / "config.yaml"
        config_file.write_text(yaml.safe_dump(cfg))
        return load_config(config_file)

    return make_config


def _log_rows(run_dir):
    with (run_dir / "log.csv").open(newline="") as log:
        return list(csv.DictReader(log))


@pytest.mark.parametrize(
    ("layout", "protocol", "has_gallery"),
    [
        ("sessions", None, True),
        ("files", "leave_one_out", False),
        ("sessions", "leave_one_out", False),
        ("files", "gallery", True),
    ],
)
def test_fine_tune_layouts(fine_tune_config, tmp_path, capsys, layout, protocol, has_gallery):
    cfg = fine_tune_config(layout, protocol)
    cfg["training"]["miner"] = "random"
    run_dir = tmp_path / "run"

    assert runner.train(cfg, run_dir) == run_dir

    rows = _log_rows(run_dir)
    assert [int(row["epoch"]) for row in rows] == [0, 1, 2]
    assert all(float(row["loss"]) >= 0 for row in rows[1:])
    assert all(0 <= float(row["val_recall_at_1"]) <= 1 for row in rows)
    with Image.open(run_dir / "curves.png") as curves:
        assert curves.format == "PNG"
        curves.verify()
    with np.load(run_dir / "snapshots.npz") as snapshots:
        assert len(snapshots["labels"]) == 8
        assert snapshots["epoch_002"].shape == (8, 16)

    splits = json.loads((run_dir / "metadata.json").read_text())["splits"]
    assert set(splits) == {"train", "val", "test"}
    for split, record in splits.items():
        assert record["crops"] == 8
        assert len(record["sha256"]) == 64
        if layout == "files":
            assert record["sha256"] == hashlib.sha256(Path(cfg["splits"][split]).read_bytes()).hexdigest()

    checkpoint = torch.load(run_dir / "best.pt", weights_only=True, map_location="cpu")
    assert (checkpoint.get("threshold") is not None) == has_gallery
    assert (run_dir / "gallery_ours.npz").is_file() == has_gallery
    assert (run_dir / "gallery_frozen.npz").is_file() == has_gallery
    output = capsys.readouterr().out.lower()
    if not has_gallery:
        assert "skip" in output and "threshold" in output and "galleries" in output


def test_early_stopping_stops_and_keeps_best(fine_tune_config, tmp_path, monkeypatch):
    cfg = fine_tune_config("files", "leave_one_out")
    cfg["training"].update(epochs=6, patience=2)
    # The before-training score is logged at epoch 0. The first trained epoch scores 0.5.
    scores = iter([0.6, 0.5, 0.4, 0.4, 0.4, 0.4, 0.4])

    def score_validation(embed_fn, cfg, crops_by_split):
        score = next(scores)
        return {"recall_at_1": score, "recall_at_5": 1.0, "queries": 8, "dropped": 0}

    monkeypatch.setattr(runner, "score_validation", score_validation)
    run_dir = runner.train(cfg, tmp_path / "run")

    rows = _log_rows(run_dir)
    assert [int(row["epoch"]) for row in rows] == [0, 1, 2, 3]
    assert [float(row["val_recall_at_1"]) for row in rows] == [0.6, 0.5, 0.4, 0.4]
    checkpoint = torch.load(run_dir / "best.pt", weights_only=True, map_location="cpu")
    assert checkpoint["epoch"] == 1


@pytest.mark.parametrize("layout", ["sessions", "files"])
def test_train_tune_on_validation_fine_tune(fine_tune_config, tmp_path, monkeypatch, layout):
    cfg = fine_tune_config(layout)
    test_pictures = (
        set((tmp_path / "crops" / "test").rglob("*.jpg"))
        if layout == "sessions"
        else {tmp_path / line for line in Path(cfg["splits"]["test"]).read_text().splitlines()}
    )
    open_image = Image.open

    def reject_test_picture(path, *args, **kwargs):
        if isinstance(path, (str, Path)):
            assert Path(path) not in test_pictures, f"Opened a test split picture: {path}"
        return open_image(path, *args, **kwargs)

    monkeypatch.setattr(Image, "open", reject_test_picture)
    run_dir = runner.train(cfg, tmp_path / "run")

    assert (run_dir / "best.pt").is_file()
    assert (run_dir / "curves.png").is_file()


@pytest.mark.parametrize(("p", "expected"), [(2, 2), (8, 1)])
def test_null_batches_per_epoch_runs_a_full_pass(fine_tune_config, tmp_path, monkeypatch, p, expected):
    cfg = fine_tune_config("files")
    cfg["training"].update(batch={"p": p, "k": 2}, batches_per_epoch=None, epochs=1)
    pk_batches = runner.pk_batches
    batches = []

    def count_batches(*args, **kwargs):
        for batch in pk_batches(*args, **kwargs):
            batches.append(batch)
            yield batch

    monkeypatch.setattr(runner, "pk_batches", count_batches)

    runner.train(cfg, tmp_path / "run")

    assert len(batches) == expected
