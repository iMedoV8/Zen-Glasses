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


ANNOS_SPLIT = {
    "in_distribution": "train",
    "pose": "pose",
    "distractors": "objects",
    "pose_and_distractors": "all",
}


def _real_layout_pods(root, *, wrong_count=False, test_classes=TEST_CLASSES, annos_names=None):
    """The layout of the real download (revision f7ae378e): no picture paths; each row's group is in
    a scene_type column; pods_image_annos.json uses its own names (train, objects, pose, all)."""
    (root / "data").mkdir(parents=True)
    classes = (*test_classes, *VAL_CLASSES)
    annos_names = annos_names or {}
    info = {
        "classes": list(classes),
        "class_to_split": {c: ("val" if c in VAL_CLASSES else "test") for c in classes},
    }
    (root / "pods_info.json").write_text(json.dumps(info))
    annos, train_rows, test_rows = {}, [], []
    for index, name in enumerate(classes):
        names = [f"{name}_{n}" for n in range(3 + 2 * len(SPLITS))]
        for i in range(3):
            annos[names.pop()] = {"class": annos_names.get(name, name), "test_split": "train"}
            train_rows.append(
                {"image": {"bytes": _png((index, i, 0)), "path": None}, "label": name, "scene_type": "train"}
            )
        for split in SPLITS:
            for i in range(2):
                annos[names.pop()] = {"class": annos_names.get(name, name), "test_split": ANNOS_SPLIT[split]}
                row = {
                    "image": {"bytes": _png((index, 9, i)), "path": None},
                    "label": name,
                    "scene_type": split,
                }
                test_rows.append(row)
    if wrong_count:
        test_rows[0]["scene_type"] = "pose"  # an in_distribution picture now claims to be a pose picture
    pd.DataFrame(train_rows).to_parquet(root / "data/train-00000-of-00001.parquet")
    pd.DataFrame(test_rows).to_parquet(root / "data/test-00000-of-00001.parquet")
    (root / "pods_image_annos.json").write_text(json.dumps(annos))


def test_data_no_leaks_pods_reads_the_real_layout_by_scene_type(tmp_path):
    from zen_glasses.data.pods import extract

    source, pictures, out = tmp_path / "hf", tmp_path / "pictures", tmp_path / "lists"
    _real_layout_pods(source)
    counts = extract(source, pictures, out, test_objects=len(TEST_CLASSES))
    assert counts["teach"] == 3 * len(TEST_CLASSES)
    for split in SPLITS:
        rows = (out / f"{split}.txt").read_text().splitlines()
        assert len(rows) == 2 * len(TEST_CLASSES) and len(set(rows)) == len(rows)
        assert all(row.startswith(f"{split}/") for row in rows)
    assert {p.relative_to(pictures).parts[1] for p in pictures.rglob("*.png")} == set(TEST_CLASSES)

    _real_layout_pods(tmp_path / "hf2", wrong_count=True)
    with pytest.raises(ValueError, match="pods_image_annos"):
        extract(tmp_path / "hf2", tmp_path / "p2", tmp_path / "l2", test_objects=len(TEST_CLASSES))
    assert not (tmp_path / "l2").exists() and not (tmp_path / "p2").exists()


def test_data_no_leaks_pods_matches_the_annotations_older_object_name(tmp_path):
    """The real annotations call mugs_pink_plain mugs_pink_hyojin (same 183 pictures)."""
    from zen_glasses.data.pods import extract

    classes = ("mugs_a", "mugs_pink_plain", "shoes_a", "shoes_b")
    source = tmp_path / "hf"
    _real_layout_pods(source, test_classes=classes, annos_names={"mugs_pink_plain": "mugs_pink_hyojin"})
    extract(source, tmp_path / "pictures", tmp_path / "lists", test_objects=len(classes))
    assert (tmp_path / "lists/objects.txt").read_text().splitlines() == sorted(classes)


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
