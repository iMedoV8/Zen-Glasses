import csv
import hashlib
import json
import socket
import sys
from pathlib import Path
from statistics import mean, stdev

import numpy as np
import pytest
import yaml
from PIL import Image

from zen_glasses.common import ROOT, check_config, list_split, load_config
from zen_glasses.evaluate.runs import RecordedRun
from zen_glasses.train import runner
from zen_glasses.train.records import split_fingerprint


@pytest.fixture
def search_config(tmp_path, monkeypatch):
    monkeypatch.setenv("ZEN_DEVICE", "cpu")

    def reject_connection(*args, **kwargs):
        raise AssertionError("Search tests must run without the network")

    monkeypatch.setattr(socket.socket, "connect", reject_connection)
    raw = yaml.safe_load((ROOT / "configs/fake_rung4.yaml").read_text())
    raw.pop("search", None)
    del raw["objects"]
    raw.update(data_dir=str(tmp_path), label_rule="sop_product", splits={})
    raw["training"].update(epochs=2, batches_per_epoch=1)
    rng = np.random.default_rng(0)
    test_pictures = set()
    for name, products in (("train", range(8)), ("val", range(8, 11)), ("test", range(11, 13))):
        paths = []
        for product in products:
            for image in range(2):
                path = tmp_path / f"{product}_{image}.png"
                pixels = rng.integers(0, 256, size=(32, 32, 3), dtype=np.uint8)
                Image.fromarray(pixels).save(path)
                paths.append(path.name)
                if name == "test":
                    test_pictures.add(path)
        split = tmp_path / f"{name}.txt"
        split.write_text("\n".join(paths) + "\n")
        raw["splits"][name] = str(split)

    open_image = Image.open

    def reject_test_pictures(path, *args, **kwargs):
        if isinstance(path, (str, Path)):
            assert Path(path) not in test_pictures, f"Opened a test picture: {path}"
        return open_image(path, *args, **kwargs)

    monkeypatch.setattr(Image, "open", reject_test_pictures)
    path = tmp_path / "config.yaml"
    path.write_text(yaml.safe_dump(raw))
    cfg = load_config(path)
    cfg["run_dir"] = str(tmp_path / "runs" / raw["run_name"])
    cfg["search"] = {
        "trials": 3,
        "subset": 0.3,
        "epochs": 1,
        "seed": 17,
        "split": "val",
        "space": {
            "lr.backbone": {"type": "log_float", "low": 1e-6, "high": 1e-4},
            "training.weight_decay": {"type": "float", "low": 0.01, "high": 0.1},
            "training.batch.p": {"type": "choice", "values": [2, 3]},
        },
    }
    return cfg


def test_train_callback_stops_after_validation_and_records_overridden_crops(search_config, tmp_path):
    cfg = search_config
    splits = {"train": list_split(cfg, "train")[:4], "val": list_split(cfg, "val")[:4]}
    scores = []

    def stop(epoch, score):
        scores.append((epoch, score))
        return True

    run_dir = runner.train(cfg, tmp_path / "callback", on_epoch=stop, crops_override=splits)

    with (run_dir / "log.csv").open(newline="") as log:
        rows = list(csv.DictReader(log))
    assert [int(row["epoch"]) for row in rows] == [0, 1]
    assert scores == [(1, pytest.approx(float(rows[1]["val_recall_at_1"]), abs=0.00005))]
    record = json.loads((run_dir / "metadata.json").read_text())
    assert record["splits"] == {
        name: {"crops": len(crops), "sha256": split_fingerprint([crop.path for crop in crops], tmp_path)}
        for name, crops in splits.items()
    }


def test_search_saves_trials_and_a_valid_best_config(search_config):
    from zen_glasses.train.search import run_mode

    cfg = search_config
    out = run_mode(cfg, "search")

    with (out / "trials.csv").open(newline="") as file:
        rows = list(csv.DictReader(file))
    assert len(rows) == 3
    for row in rows:
        settings = json.loads(row["settings"])
        assert 1e-6 <= settings["lr.backbone"] <= 1e-4
        assert 0.01 <= settings["training.weight_decay"] <= 0.1
        assert settings["training.batch.p"] in [2, 3]
        assert row["state"] == "COMPLETE"
        assert int(row["epochs_run"]) == 1
        record = json.loads((out / f"trial_{row['number']}" / "metadata.json").read_text())
        assert record["splits"]["train"]["crops"] == 6
        assert record["seed"] == cfg["search"]["seed"]
        assert record["config"]["training"]["patience"] is None

    best = json.loads((out / "best.json").read_text())
    best_config = yaml.safe_load((out / "best_config.yaml").read_text())
    check_config(best_config)
    assert best["recall_at_1"] == max(float(row["recall_at_1"]) for row in rows)
    assert best_config["training"]["lr"]["backbone"] == best["settings"]["lr.backbone"]
    assert best_config["training"]["weight_decay"] == best["settings"]["training.weight_decay"]
    assert best_config["training"]["batch"]["p"] == best["settings"]["training.batch.p"]
    assert best_config["training"]["epochs"] == cfg["training"]["epochs"]


def test_folds_hold_out_whole_products_and_use_only_the_training_split(search_config, monkeypatch):
    from zen_glasses.train import search

    cfg = search_config
    outside_train = {Path(cfg["splits"][name]) for name in ("val", "test")}
    open_path = Path.open
    train = search.train
    held_out = []

    def guard_split_files(path, *args, **kwargs):
        assert path not in outside_train, f"Opened an unused split file: {path}"
        return open_path(path, *args, **kwargs)

    def inspect_crops(cfg, run_dir, *, crops_override, **kwargs):
        training = {crop.object_id for crop in crops_override["train"]}
        validation = {crop.object_id for crop in crops_override["val"]}
        assert training.isdisjoint(validation)
        assert training | validation == set(map(str, range(8)))
        held_out.append(validation)
        return train(cfg, run_dir, crops_override=crops_override, **kwargs)

    monkeypatch.setattr(Path, "open", guard_split_files)
    monkeypatch.setattr(search, "train", inspect_crops)
    out = search.run_mode(cfg, "folds")

    record = json.loads((out / "folds.json").read_text())
    assert len(record["scores"]) == len(record["run_dirs"]) == len(held_out) == 3
    assert set().union(*held_out) == set(map(str, range(8)))
    assert sum(map(len, held_out)) == 8
    assert record["mean"] == pytest.approx(mean(record["scores"]))
    assert record["std"] == pytest.approx(stdev(record["scores"]))


def test_seeds_saves_three_full_training_runs(search_config):
    from zen_glasses.train.search import run_mode

    out = run_mode(search_config, "seeds")

    record = json.loads((out / "seeds.json").read_text())
    assert len(record["scores"]) == len(record["run_dirs"]) == 3
    assert record["mean"] == pytest.approx(mean(record["scores"]))
    assert record["std"] == pytest.approx(stdev(record["scores"]))
    for seed, folder in enumerate(record["run_dirs"]):
        metadata = json.loads((Path(folder) / "metadata.json").read_text())
        assert metadata["seed"] == seed
        assert metadata["splits"]["train"]["crops"] == 16


def test_repeat_run_records_seed_runs_can_be_evaluated_without_the_test_split(search_config, monkeypatch):
    from zen_glasses.train.search import run_mode

    cfg = search_config
    test_file = Path(cfg["splits"]["test"])
    for method in ("open", "read_bytes", "read_text"):
        original = getattr(Path, method)

        def guard(path, *args, _original=original, **kwargs):
            assert path != test_file, "Opened the test split file"
            return _original(path, *args, **kwargs)

        monkeypatch.setattr(Path, method, guard)

    out = run_mode(cfg, "seeds")

    run_dirs = [Path(folder) for folder in json.loads((out / "seeds.json").read_text())["run_dirs"]]
    assert [folder.name for folder in run_dirs] == [f"{cfg['run_name']}-seed{seed}" for seed in range(3)]
    hashes = {
        name: hashlib.sha256(Path(cfg["splits"][name]).read_bytes()).hexdigest() for name in ("train", "val")
    }
    for folder in run_dirs:
        scored = RecordedRun(folder).reproduce_validation()
        assert scored.sha256 == hashes["val"]
        recorded = json.loads((folder / "metadata.json").read_text())["splits"]
        assert {name: split["sha256"] for name, split in recorded.items()} == hashes


@pytest.mark.parametrize("mode", ["search", "folds", "seeds"])
@pytest.mark.parametrize("same_split_file", [False, True])
def test_train_tune_on_validation_search_refuses_test(
    search_config, tmp_path, monkeypatch, mode, same_split_file
):
    from zen_glasses.train import search

    cfg = {key: value for key, value in search_config.items() if key not in ("run_dir", "objects_by_id")}
    if same_split_file:
        cfg["splits"]["val"] = cfg["splits"]["test"]
    else:
        cfg["search"]["split"] = "test"
    path = tmp_path / "unsafe.yaml"
    path.write_text(yaml.safe_dump(cfg))

    def reject_training(*args, **kwargs):
        raise AssertionError("Refuse the test split before training")

    monkeypatch.setattr(search, "train", reject_training)
    monkeypatch.setattr(sys, "argv", ["zen_glasses.train.search", "--config", str(path), "--mode", mode])
    with pytest.raises(SystemExit, match="train-tune-on-validation"):
        search.main()
