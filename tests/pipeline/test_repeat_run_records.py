import csv
import hashlib
import json
import re

import numpy as np
import pytest
import torch
import yaml
from PIL import Image

from zen_glasses.common import ROOT, load_config
from zen_glasses.train import runner
from zen_glasses.train.records import split_fingerprint
from zen_glasses.train.runner import train


@pytest.fixture
def crop_config(tmp_path, monkeypatch):
    monkeypatch.setenv("ZEN_DEVICE", "cpu")
    config = yaml.safe_load((ROOT / "configs/fake.yaml").read_text())
    config["objects"] = config["objects"][:3]
    config["data_dir"] = str(tmp_path)
    config["backbone"] = {"name": "stand_in", "pretrained": False}
    config["image_size"] = 32
    config["training"].update(epochs=2, batches_per_epoch=2, batch={"p": 3, "k": 2})

    rng = np.random.default_rng(42)
    for session in ("s1", "s2", "s3", "s4"):
        for obj in config["objects"]:
            folder = tmp_path / "crops" / session / obj["id"]
            folder.mkdir(parents=True)
            for number in range(4):
                pixels = rng.integers(0, 256, size=(32, 32, 3), dtype=np.uint8)
                Image.fromarray(pixels).save(folder / f"{number}.jpg")

    path = tmp_path / "config.yaml"
    path.write_text(yaml.safe_dump(config))
    return path


def test_repeat_run_records(crop_config, tmp_path):
    recalls, records = [], []
    for name in ("run_a", "run_b"):
        run_dir = tmp_path / name
        assert train(load_config(crop_config), run_dir=run_dir) == run_dir
        with (run_dir / "log.csv").open(newline="") as log:
            rows = list(csv.DictReader(log))
        assert [int(row["epoch"]) for row in rows] == [0, 1, 2]
        recalls.append([float(row["val_recall_at_1"]) for row in rows])
        records.append(json.loads((run_dir / "metadata.json").read_text()))

    np.testing.assert_allclose(recalls[0], recalls[1], atol=0.005, rtol=0)
    splits = records[0]["splits"]
    assert records[1]["splits"] == splits
    assert set(splits) == {"train", "val", "test"}
    for record in records:
        assert record["config"]["data_dir"] == str(tmp_path)
        assert record["config"]["training"]["batch"] == {"p": 3, "k": 2}
        assert record["seed"] == 42
        assert record["git_commit"]
        assert set(record["versions"]) == {"python", "torch", "torchvision", "timm", "numpy"}
        assert all(record["versions"].values())
        assert record["device"] == "cpu"
        assert record["started_at"]

    for split, count in [("train", 24), ("val", 12), ("test", 12)]:
        assert splits[split]["crops"] == count
        assert re.fullmatch(r"[0-9a-f]{64}", splits[split]["sha256"])

    folder = tmp_path / "crops" / "s1" / records[0]["config"]["objects"][0]["id"]
    (folder / "added.jpg").write_bytes((folder / "0.jpg").read_bytes())
    config = load_config(crop_config)
    for split, sessions in config["splits"].items():
        paths = [path for session in sessions for path in (tmp_path / "crops" / session).rglob("*.jpg")]
        changed = split_fingerprint(paths, tmp_path) != splits[split]["sha256"]
        assert changed == (split == "train")


def test_run_records_an_empty_test_split(crop_config, tmp_path):
    config = load_config(crop_config)
    config["splits"]["test"] = []
    run_dir = train(config, run_dir=tmp_path / "run")

    record = json.loads((run_dir / "metadata.json").read_text())
    assert record["splits"]["test"] == {"crops": 0, "sha256": hashlib.sha256(b"").hexdigest()}


@pytest.mark.parametrize(
    ("requested", "native_bf16", "expected"),
    [
        pytest.param("bf16", False, "float32", id="cpu-fallback"),
        pytest.param("bf16", True, "bf16", id="native-bf16"),
        pytest.param(None, False, "float32", id="unset"),
    ],
)
def test_repeat_run_records_precision_used(
    crop_config, tmp_path, monkeypatch, requested, native_bf16, expected
):
    config = load_config(crop_config)
    if requested is None:
        config["training"].pop("mixed_precision", None)
    else:
        config["training"]["mixed_precision"] = requested
    if native_bf16:
        # Simulate the native bf16 choice with a real autocast context on CPU.
        monkeypatch.setattr(
            runner,
            "autocast_context",
            lambda device, mode: (torch.autocast(device.type, dtype=torch.bfloat16), False),
        )

    run_dir = train(config, run_dir=tmp_path / "run")

    record = json.loads((run_dir / "metadata.json").read_text())
    assert record["precision_used"] == expected


def test_run_records_hash_split_files_without_pictures_and_omit_an_absent_test(tmp_path):
    from zen_glasses.train.records import write_run_metadata

    contents = b"bicycle_final/111085122871_0.JPG\n\nchair_final/222_0.JPG\n"
    paths = {}
    for name in ("train", "val", "test"):
        path = tmp_path / f"{name}.txt"
        path.write_bytes(contents)
        paths[name] = str(path)
    config = {"data_dir": str(tmp_path), "splits": paths, "method": "frozen_knn"}

    record = write_run_metadata(tmp_path, config, "cpu", {})

    assert record["splits"] == {
        name: {"crops": 2, "sha256": hashlib.sha256(contents).hexdigest()}
        for name in ("train", "val", "test")
    }
    del paths["test"]
    assert "test" not in write_run_metadata(tmp_path, config, "cpu", {})["splits"]
