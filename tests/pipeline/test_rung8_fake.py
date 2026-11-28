import csv
import hashlib
import json
import socket

import numpy as np
import pytest
import yaml
from PIL import Image

from zen_glasses.common import ROOT, ConfigError, load_config
from zen_glasses.train.runner import train


def _make_crops(root, sessions, objects, seed):
    rng = np.random.default_rng(seed)
    for session in sessions:
        for obj in objects:
            folder = root / "crops" / session / obj
            folder.mkdir(parents=True, exist_ok=True)
            for image in range(2):
                pixels = rng.integers(0, 256, size=(32, 32, 3), dtype=np.uint8)
                Image.fromarray(pixels).save(folder / f"{image}.png")


def _write_config(tmp_path, name, **changes):
    raw = yaml.safe_load((ROOT / "configs/fake_rung8.yaml").read_text())
    raw.pop("search", None)
    raw.pop("init_from", None)
    raw["data_dir"] = str(tmp_path / "ours")
    raw["image_size"] = 32
    raw["training"].update(batch={"p": 2, "k": 2}, epochs=2, batches_per_epoch=2, patience=None)
    raw["extra_val"] = {
        "name": "sop_val",
        "data_dir": str(tmp_path / "sop"),
        "splits": {"val": ["v1"]},
        "eval_protocol": "leave_one_out",
    }
    raw.update(changes)
    path = tmp_path / f"{name}.yaml"
    path.write_text(yaml.safe_dump(raw))
    return path


@pytest.fixture
def fake_world(tmp_path, monkeypatch):
    monkeypatch.setenv("ZEN_DEVICE", "cpu")

    def reject_connection(*args, **kwargs):
        raise AssertionError("Fake rung 8 must run without the network")

    monkeypatch.setattr(socket.socket, "connect", reject_connection)
    _make_crops(tmp_path / "ours", ("s1", "s2", "s3"), ["mug_a", "mug_b"], seed=0)
    _make_crops(tmp_path / "sop", ("v1",), ["p1", "p2", "p3"], seed=1)
    return tmp_path


def test_rung8_has_no_item_list_and_uses_every_item_folder(fake_world):
    cfg = load_config(_write_config(fake_world, "first"))
    assert "objects" not in yaml.safe_load((ROOT / "configs/fake_rung8.yaml").read_text())
    run_dir = train(cfg, fake_world / "first_run")
    with (run_dir / "log.csv").open(newline="") as log:
        assert len(list(csv.DictReader(log))) == 3


def test_init_from_reproduces_the_checkpoint_score_and_records_it(fake_world):
    first_dir = train(load_config(_write_config(fake_world, "first")), fake_world / "first_run")
    with (first_dir / "log.csv").open(newline="") as log:
        first_best = max(float(row["val_recall_at_1"]) for row in list(csv.DictReader(log))[1:])

    second = load_config(_write_config(fake_world, "second", init_from=str(first_dir)))
    second_dir = train(second, fake_world / "second_run")

    with (second_dir / "log.csv").open(newline="") as log:
        epoch0 = float(next(csv.DictReader(log))["val_recall_at_1"])
    assert epoch0 == pytest.approx(first_best, abs=1e-6)
    metadata = json.loads((second_dir / "metadata.json").read_text())
    assert metadata["init_from"].endswith("best.pt")
    assert metadata["init_from_sha256"] == hashlib.sha256((first_dir / "best.pt").read_bytes()).hexdigest()


def test_init_from_refuses_a_different_model(fake_world):
    first_dir = train(load_config(_write_config(fake_world, "first")), fake_world / "first_run")
    raw = yaml.safe_load(_write_config(fake_world, "bad", init_from=str(first_dir)).read_text())
    raw["model"]["embed_dim"] = 8
    path = fake_world / "bad.yaml"
    path.write_text(yaml.safe_dump(raw))
    with pytest.raises(ConfigError, match="init_from.*embed_dim"):
        train(load_config(path), fake_world / "bad_run")


def test_forgetting_check_saves_extra_validation_before_and_after(fake_world):
    run_dir = train(load_config(_write_config(fake_world, "first")), fake_world / "first_run")
    scores = json.loads((run_dir / "scores.json").read_text())
    assert 0 <= scores["extra_val_before"] <= 1
    assert 0 <= scores["extra_val_after"] <= 1
    assert scores["extra_val_name"] == "sop_val"
    assert scores["best_epoch"] >= 1
