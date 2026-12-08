"""PODS reader (Decision 24): a final test only, its test objects, 3 teaching pictures each."""

import io
import json

import pandas as pd
import pytest
from PIL import Image

from zen_glasses.common import ConfigError, check_config

SPLITS = ("in_distribution", "pose", "distractors", "pose_and_distractors")
TEST_CLASSES = ("mugs_a", "mugs_b", "shoes_a", "shoes_b")
VAL_CLASSES = ("mugs_val", "shoes_val")


def _png(colour):
    buffer = io.BytesIO()
    Image.new("RGB", (8, 8), colour).save(buffer, format="PNG")
    return buffer.getvalue()


def _fake_pods(root, *, drop_path=False):
    (root / "data").mkdir(parents=True)
    classes = (*TEST_CLASSES, *VAL_CLASSES)
    info = {
        "classes": list(classes),
        "class_to_split": {c: ("val" if c in VAL_CLASSES else "train") for c in classes},
    }
    (root / "pods_info.json").write_text(json.dumps(info))
    annos, train_rows, test_rows = {}, [], []
    for index, name in enumerate(classes):
        for i in range(3):
            stem = f"{name}_teach_{i}"
            annos[stem] = {"class": name, "split": "train", "test_split": None}
            train_rows.append({"image": {"bytes": _png((index, i, 0)), "path": f"{stem}.png"}, "label": name})
        for split in SPLITS:
            stem = f"{name}_{split}"
            annos[stem] = {"class": name, "split": "test", "test_split": split}
            test_rows.append({"image": {"bytes": _png((index, 9, 9)), "path": f"{stem}.png"}, "label": name})
    if drop_path:
        for row in train_rows + test_rows:
            row["image"] = {"bytes": row["image"]["bytes"], "path": None}
    pd.DataFrame(train_rows).to_parquet(root / "data/train-00000-of-00001.parquet")
    pd.DataFrame(test_rows).to_parquet(root / "data/test-00000-of-00001.parquet")
    (root / "pods_image_annos.json").write_text(json.dumps(annos))


def test_data_no_leaks_pods_writes_only_test_objects(tmp_path):
    from zen_glasses.data.pods import extract

    source, pictures, out = tmp_path / "hf", tmp_path / "pictures", tmp_path / "lists"
    _fake_pods(source)
    counts = extract(source, pictures, out, test_objects=len(TEST_CLASSES))
    assert (out / "objects.txt").read_text().splitlines() == sorted(TEST_CLASSES)
    teach = (out / "teach.txt").read_text().splitlines()
    assert len(teach) == 3 * len(TEST_CLASSES) and counts["teach"] == len(teach)
    for split in SPLITS:
        rows = (out / f"{split}.txt").read_text().splitlines()
        assert len(rows) == len(TEST_CLASSES)
        assert all(row.startswith(f"{split}/") for row in rows)
    written = {p.relative_to(pictures).parts[1] for p in pictures.rglob("*.png")}
    assert written == set(TEST_CLASSES)  # no validation class is ever written

    from zen_glasses.data.splits import read_split_file

    crops = read_split_file(out / "pose.txt", pictures, "pods_object")
    assert sorted(c.object_id for c in crops) == sorted(TEST_CLASSES)
    with pytest.raises(FileExistsError):
        extract(source, tmp_path / "pictures2", out, test_objects=len(TEST_CLASSES))


def test_data_no_leaks_pods_stops_without_a_join_key_or_the_right_count(tmp_path):
    from zen_glasses.data.pods import extract

    _fake_pods(tmp_path / "hf", drop_path=True)
    with pytest.raises(ValueError, match="columns"):
        extract(tmp_path / "hf", tmp_path / "pictures", tmp_path / "lists", test_objects=len(TEST_CLASSES))
    _fake_pods(tmp_path / "hf2")
    with pytest.raises(ValueError, match="70"):
        extract(tmp_path / "hf2", tmp_path / "p2", tmp_path / "l2")
    assert not (tmp_path / "l2").exists()


def test_data_no_leaks_configs_refuse_pods_lists():
    config = {
        "data_dir": "datasets/pods/pictures",
        "run_name": "x",
        "splits": {"train": "splits/pods_v1/teach.txt", "val": "splits/pods_v1/pose.txt"},
        "label_rule": "sop_product",
        "image_size": 32,
        "method": "frozen_knn",
        "backbone": {"name": "stand_in", "pretrained": False},
    }
    with pytest.raises(ConfigError, match="PODS"):
        check_config(config)
    config["splits"] = {"train": ["s1"], "val": ["s2"]}
    del config["label_rule"]
    config["extra_val"] = {
        "name": "p",
        "data_dir": "d",
        "splits": {"val": "splits/pods_v1/pose.txt"},
        "label_rule": "sop_product",
    }
    with pytest.raises(ConfigError, match="PODS"):
        check_config(config)


def test_data_no_leaks_pods_refuses_names_that_leave_the_folder(tmp_path):
    from zen_glasses.data.pods import extract

    source = tmp_path / "hf"
    _fake_pods(source)
    info = json.loads((source / "pods_info.json").read_text())
    info["class_to_split"]["../../escape"] = info["class_to_split"].pop("mugs_a")
    (source / "pods_info.json").write_text(json.dumps(info))
    with pytest.raises(ValueError, match="unsafe object"):
        extract(source, tmp_path / "pictures", tmp_path / "lists", test_objects=len(TEST_CLASSES))
    assert not (tmp_path / "pictures").exists() and not (tmp_path / "escape").exists()


def test_data_no_leaks_pods_stops_on_an_incomplete_query_split(tmp_path):
    from zen_glasses.data.pods import extract

    source = tmp_path / "hf"
    _fake_pods(source)
    frame = pd.read_parquet(source / "data/test-00000-of-00001.parquet")
    frame = frame[[image["path"] != "shoes_b_distractors.png" for image in frame["image"]]]
    frame.to_parquet(source / "data/test-00000-of-00001.parquet")
    with pytest.raises(ValueError, match="distractors"):
        extract(source, tmp_path / "pictures", tmp_path / "lists", test_objects=len(TEST_CLASSES))
    assert not (tmp_path / "lists").exists()
