"""Rungs 7 and 8 under Decision 24 (training for moved items), on tiny generated data."""

import json
import socket

import numpy as np
import pytest
import yaml
from PIL import Image

from zen_glasses.common import ROOT, ConfigError, load_config
from zen_glasses.data.core50 import write_lists
from zen_glasses.evaluate import moved_item
from zen_glasses.train import frozen
from zen_glasses.train.runner import train
from zen_glasses.train.search import run_mode


def _core50(root, rng, objects=3, frames=6):
    for session in range(1, 12):
        for obj in range(1, objects + 1):
            folder = root / f"s{session}" / f"o{obj}"
            folder.mkdir(parents=True)
            base = rng.integers(0, 256, size=3)
            for frame in range(frames):
                pixels = np.clip(base + rng.integers(-30, 30, size=(32, 32, 3)), 0, 255).astype(np.uint8)
                Image.fromarray(pixels).save(folder / f"C_{session:02}_{obj:02}_{frame:03}.png")


def _sop(root, lists, rng):
    """SOP-like product photos on white, so the background swap can fire."""
    for split, products in (("train", range(0, 4)), ("val", range(4, 7)), ("test", range(7, 9))):
        rows = []
        for product in products:
            for picture in range(3):
                image = Image.new("RGB", (32, 32), "white")
                image.paste(tuple(int(v) for v in rng.integers(0, 200, size=3)), (8, 8, 24, 24))
                name = f"{product}_{picture}.jpg"
                image.save(root / name) if root.exists() else (root.mkdir(), image.save(root / name))
                rows.append(name)
        (lists / f"{split}.txt").write_text("\n".join(rows) + "\n")


def _rooms(root):
    root.mkdir()
    Image.new("RGB", (40, 30), (10, 120, 40)).save(root / "room.png")
    (root / "kept.txt").write_text("room.png\n")
    return {"data_dir": str(root), "list": str(root / "kept.txt")}


@pytest.fixture
def world(tmp_path, monkeypatch):
    monkeypatch.setenv("ZEN_DEVICE", "cpu")

    def reject_connection(*args, **kwargs):
        raise AssertionError("Rungs 7 and 8 must run without the network")

    monkeypatch.setattr(socket.socket, "connect", reject_connection)
    rng = np.random.default_rng(0)
    core, core_lists, sop, sop_lists = (
        tmp_path / name for name in ("core", "core_lists", "sop", "sop_lists")
    )
    sop_lists.mkdir()
    _core50(core, rng)
    write_lists(core, core_lists, object_count=3, finds_face=lambda *a: False)
    _sop(sop, sop_lists, rng)
    return {
        "tmp": tmp_path,
        "core": core,
        "core_lists": core_lists,
        "sop": sop,
        "sop_lists": sop_lists,
        "rooms": _rooms(tmp_path / "rooms"),
    }


def _small(raw, world):
    raw.pop("search", None)
    raw.pop("init_from", None)
    raw["backbone"] = {"name": "stand_in", "pretrained": False}
    raw["image_size"] = 32
    raw["model"]["embed_dim"] = 16
    raw["training"].update(batch={"p": 2, "k": 2}, epochs=1, batches_per_epoch=2, patience=None)
    raw["training"]["augment_params"]["backgrounds"] = world["rooms"]


def _rung7(world):
    raw = yaml.safe_load((ROOT / "configs/rung7.yaml").read_text())
    _small(raw, world)
    raw["data_dir"] = str(world["sop"])
    raw["splits"] = {name: str(world["sop_lists"] / f"{name}.txt") for name in ("train", "val", "test")}
    raw["extra_val"].update(
        data_dir=str(world["core"]),
        splits={
            "train": str(world["core_lists"] / "teach.txt"),
            "val": str(world["core_lists"] / "check.txt"),
        },
    )
    path = world["tmp"] / "rung7.yaml"
    path.write_text(yaml.safe_dump(raw))
    return load_config(path)


def _rung8(world):
    raw = yaml.safe_load((ROOT / "configs/rung8.yaml").read_text())
    _small(raw, world)
    raw["data_dir"] = str(world["core"])
    lists = world["core_lists"]
    raw["splits"] = {
        "train": str(lists / "train.txt"),
        "gallery": str(lists / "teach.txt"),
        "val": str(lists / "check.txt"),
        "test": str(lists / "test.txt"),
    }
    raw["extra_val"].update(data_dir=str(world["sop"]), splits={"val": str(world["sop_lists"] / "val.txt")})
    path = world["tmp"] / "rung8.yaml"
    path.write_text(yaml.safe_dump(raw))
    return load_config(path)


def test_train_ladder_rung7_and_rung8_configs_follow_decision_24():
    rung7, rung8 = load_config("configs/rung7.yaml"), load_config("configs/rung8.yaml")
    assert rung7["selection"] == rung8["selection"] == "mean"
    assert rung7["extra_val"]["splits"] == {
        "train": "splits/core50_v1/teach.txt",
        "val": "splits/core50_v1/check.txt",
    }
    assert rung7["extra_val"]["label_rule"] == "core50_object"
    params = rung7["training"]["augment_params"]
    assert (params["background_p"], params["background_border"], params["background_white"]) == (
        0.5,
        0.9,
        240,
    )
    assert (params["lamp_p"], params["lamp_kelvin"]) == (0.5, [2700, 6500])
    assert rung8["init_from"] == "runs/rung7"
    assert rung8["splits"]["gallery"] == "splits/core50_v1/teach.txt"
    assert rung8["splits"]["train"] == "splits/core50_v1/train.txt"
    assert "loso_sessions" not in rung8["search"]
    assert rung8["training"]["lr"]["backbone"] == pytest.approx(rung7["training"]["lr"]["backbone"] / 10)
    assert rung8["training"]["lr"]["head"] == pytest.approx(rung7["training"]["lr"]["head"] / 10)


def test_train_evaluate_gallery_split_is_used_when_given():
    asked = []

    def embed(name):
        asked.append(name)
        return np.eye(2, dtype=np.float32) if name != "val" else np.eye(2, dtype=np.float32)[[0]]

    class C:
        def __init__(self, label):
            self.object_id = label

    crops = {"train": [C("a"), C("a"), C("b")], "gallery": [C("a"), C("b")], "val": [C("a")]}
    scores = frozen.score_validation(embed, {"splits": {"val": ["s"]}, "eval_protocol": "gallery"}, crops)
    assert "gallery" in asked and "train" not in asked
    assert scores["recall_at_1"] == 1.0


def test_train_ladder_rung8_trains_on_core50_and_moved_item_scores_it(world):
    run = train(_rung8(world), world["tmp"] / "rung8_run")
    metadata = json.loads((run / "metadata.json").read_text())
    assert "gallery" in metadata["splits"]
    scores = json.loads((run / "scores.json").read_text())
    assert scores["extra_val_name"] == "sop_val"

    record = moved_item.score_run(
        run,
        data_dir=world["core"],
        teach=world["core_lists"] / "teach.txt",
        check=world["core_lists"] / "check.txt",
    )
    assert record["sop_val_source"] == "scores.json"
    assert record["sop_val_recall_at_1"] == scores["extra_val_after"]
    assert record["mean"] == pytest.approx((record["recall_at_1"] + record["sop_val_recall_at_1"]) / 2)
    assert json.loads((run / "moved_item.json").read_text())["queries"] == 3 * 2  # every 5th of 6 frames


def test_train_evaluate_moved_item_for_a_rung7_run(world):
    run = train(_rung7(world), world["tmp"] / "rung7_run")
    scores = json.loads((run / "scores.json").read_text())
    assert scores["extra_val_name"] == "core50_moved"
    lists = world["core_lists"]
    record = moved_item.score_run(
        run, data_dir=world["core"], teach=lists / "teach.txt", check=lists / "check.txt"
    )
    assert record["sop_val_recall_at_1"] == scores["recall_at_1"]
    assert record["recall_at_1"] == pytest.approx(scores["extra_val_after"], abs=1e-4)

    recomputed = moved_item.score_run(
        run,
        data_dir=world["core"],
        teach=lists / "teach.txt",
        check=lists / "check.txt",
        recompute_sop=True,
        sop_dir=world["sop"],
    )
    assert recomputed["sop_val_source"] == "recomputed"
    assert recomputed["sop_val_recall_at_1"] == pytest.approx(scores["recall_at_1"], abs=1e-4)


def test_train_evaluate_moved_item_refuses_test_lists(world, tmp_path):
    lists = world["core_lists"]
    with pytest.raises(ValueError, match="test list"):
        moved_item.check_lists(lists / "teach.txt", lists / "test.txt")
    sneaky = tmp_path / "check_copy.txt"
    sneaky.write_text((lists / "test.txt").read_text())
    with pytest.raises(ValueError, match="test session"):
        moved_item.check_lists(sneaky)


def test_train_ladder_rung8_has_no_product_folds(world):
    cfg = _rung8(world)
    with pytest.raises(ConfigError, match="folds"):
        run_mode(cfg, "folds")


def test_train_evaluate_moved_item_recomputes_sop_val_for_a_blend(world):
    from zen_glasses.export.blend import blend_run

    run = train(_rung7(world), world["tmp"] / "rung6_like")
    blended = blend_run(run, 1.0)
    lists = world["core_lists"]
    record = moved_item.score_run(
        blended,
        data_dir=world["core"],
        teach=lists / "teach.txt",
        check=lists / "check.txt",
        sop_dir=world["sop"],
    )
    original = json.loads((run / "scores.json").read_text())
    assert record["sop_val_source"] == "recomputed"
    assert record["blend"]["alpha"] == 1.0
    assert record["sop_val_recall_at_1"] == pytest.approx(original["recall_at_1"], abs=1e-4)


def test_data_no_leaks_core50_reader_refuses_test_sessions_and_links(world, tmp_path):
    from zen_glasses.data.splits import read_split_file

    sneaky = tmp_path / "train.txt"
    sneaky.write_text("s3/o1/C_03_01_000.png\n")
    with pytest.raises(ValueError, match="test session s3"):
        read_split_file(sneaky, world["core"], "core50_object")
    assert read_split_file(world["core_lists"] / "test.txt", world["core"], "core50_object")
    (world["core"] / "s1/o1/link.png").symlink_to(world["core"] / "s1/o1/C_01_01_000.png")
    linked = tmp_path / "check.txt"
    linked.write_text("s1/o1/link.png\n")
    with pytest.raises(ValueError, match="links"):
        read_split_file(linked, world["core"], "core50_object")


def test_train_evaluate_moved_item_reads_sop_from_this_laptop(world):
    """A downloaded run records the training computer's folders; SOP comes from --sop-dir."""
    from zen_glasses.export.blend import blend_run

    run = train(_rung7(world), world["tmp"] / "downloaded")
    metadata = json.loads((run / "metadata.json").read_text())
    metadata["config"]["data_dir"] = "/opt/ml/work/code/datasets/sop"
    (run / "metadata.json").write_text(json.dumps(metadata))
    blended = blend_run(run, 0.5)
    lists = world["core_lists"]
    record = moved_item.score_run(
        blended,
        data_dir=world["core"],
        teach=lists / "teach.txt",
        check=lists / "check.txt",
        sop_dir=world["sop"],
    )
    assert record["sop_val_source"] == "recomputed"
    metadata["splits"]["val"]["sha256"] = "0" * 64
    (blended / "metadata.json").write_text(json.dumps(metadata))
    with pytest.raises(ValueError, match="differs"):
        moved_item.score_run(
            blended,
            data_dir=world["core"],
            teach=lists / "teach.txt",
            check=lists / "check.txt",
            sop_dir=world["sop"],
        )


def test_data_no_leaks_core50_lists_keep_their_sessions(world, tmp_path):
    from zen_glasses.data.splits import read_split_file

    lists = world["core_lists"]
    swapped = tmp_path / "teach.txt"
    swapped.write_text((lists / "check.txt").read_text())
    with pytest.raises(ValueError, match="does not belong in teach.txt"):
        read_split_file(swapped, world["core"], "core50_object")
    picture = world["core"] / "s1/o1/C_01_01_000.png"
    (world["core"] / "s1/o1/hard.png").hardlink_to(picture)
    linked = tmp_path / "other.txt"
    linked.write_text("s1/o1/hard.png\n")
    with pytest.raises(ValueError, match="hard links"):
        read_split_file(linked, world["core"], "core50_object")


def test_train_evaluate_moved_item_needs_the_teach_and_check_sessions(world, tmp_path):
    from zen_glasses.data.splits import read_split_file  # noqa: F401 - same reader as training

    lists = world["core_lists"]
    gallery = tmp_path / "gallery.txt"
    gallery.write_text((lists / "check.txt").read_text())
    queries = tmp_path / "queries.txt"
    queries.write_text((lists / "teach.txt").read_text())
    with pytest.raises(ValueError, match="teaching session"):
        moved_item.score_moved_item(None, 32, "cpu", data_dir=world["core"], teach=gallery, check=queries)


def test_train_ladder_rung8_has_no_leave_one_session_out(world):
    cfg = _rung8(world)
    cfg["search"] = {
        "trials": 1,
        "epochs": 1,
        "seed": 0,
        "split": "val",
        "loso_sessions": ["s1", "s2"],
        "space": {"lr.head": {"type": "log_float", "low": 1e-5, "high": 1e-3}},
    }
    with pytest.raises(ConfigError, match="leave-one-session-out"):
        run_mode(cfg, "loso")


def test_train_tune_on_validation_main_splits_refuse_the_test_list(world):
    raw = yaml.safe_load((ROOT / "configs/rung8.yaml").read_text())
    raw["splits"]["val"] = raw["splits"]["test"]
    path = world["tmp"] / "bad.yaml"
    path.write_text(yaml.safe_dump(raw))
    with pytest.raises(ConfigError, match=r"splits\.val may not be a test split"):
        load_config(path)
    raw = yaml.safe_load((ROOT / "configs/rung7.yaml").read_text())
    raw["search"]["space"]["training.augment_params.background_p"] = {
        "type": "float",
        "low": 0.1,
        "high": 0.9,
    }
    path.write_text(yaml.safe_dump(raw))
    with pytest.raises(ConfigError, match="not searched"):
        load_config(path)


def test_train_ladder_rung7_folds_report_sop_only(world, monkeypatch):
    from zen_glasses.train import search

    seen = []

    def fake_train(cfg, folder, crops=None):
        seen.append(cfg)
        folder.mkdir(parents=True, exist_ok=True)
        return folder, 0.5

    monkeypatch.setattr(search, "_train_and_score", fake_train)
    cfg = _rung7(world)
    cfg["run_dir"] = str(world["tmp"] / "rung7")
    run_mode(cfg, "folds")
    assert seen and all("extra_val" not in c and "selection" not in c for c in seen)
