"""Final test on SOP test, CORe50's test sessions and PODS for any final model (task 137)."""

import csv
import json
import subprocess

import numpy as np
import pytest
from PIL import Image

from zen_glasses import common
from zen_glasses.evaluate import final_sets

COLOURS = {"o1": (250, 0, 0), "o2": (0, 250, 0), "o6": (0, 0, 250), "o7": (250, 250, 0)}


def _picture(path, colour):
    path.parent.mkdir(parents=True, exist_ok=True)
    Image.new("RGB", (8, 8), colour).save(path)


def _fake_embed(fn, images, size, device, batch_size=64):
    """Each picture's fingerprint is its colour, so the same object always matches itself."""
    rows = []
    for image in images:
        with Image.open(image) as picture:
            rows.append(np.asarray(picture.convert("RGB").getpixel((0, 0)), dtype=np.float32) + 1)
    rows = np.stack(rows)
    return rows / np.linalg.norm(rows, axis=1, keepdims=True)


def _core50(root):
    """Teaching pictures in s11, test pictures in s3 (2 objects of kind 0 and 2 of kind 1)."""
    data = root / "datasets/core50/core50_128x128"
    lists = root / "splits/core50_v1"
    lists.mkdir(parents=True)
    teach, test = [], []
    for obj, colour in COLOURS.items():
        for i in range(2):
            _picture(data / f"s11/{obj}/C_11_{obj}_{i}.png", colour)
            teach.append(f"s11/{obj}/C_11_{obj}_{i}.png")
            _picture(data / f"s3/{obj}/C_03_{obj}_{i}.png", colour)
            test.append(f"s3/{obj}/C_03_{obj}_{i}.png")
    (lists / "teach.txt").write_text("\n".join(teach) + "\n")
    (lists / "test.txt").write_text("\n".join(test) + "\n")


def _pods(root):
    data = root / "datasets/pods/pictures"
    lists = root / "splits/pods_v1"
    lists.mkdir(parents=True)
    objects = {"mugs_red": (250, 0, 0), "mugs_green": (0, 250, 0), "shoes_blue": (0, 0, 250)}
    teach = []
    for obj, colour in objects.items():
        for i in range(3):
            _picture(data / f"teach/{obj}/{obj}_{i}.png", colour)
            teach.append(f"teach/{obj}/{obj}_{i}.png")
    (lists / "teach.txt").write_text("\n".join(teach) + "\n")
    for group in final_sets.PODS_GROUPS:
        rows = []
        for obj, colour in objects.items():
            _picture(data / f"{group}/{obj}/{obj}_q.png", colour)
            rows.append(f"{group}/{obj}/{obj}_q.png")
        (lists / f"{group}.txt").write_text("\n".join(rows) + "\n")


class _Run:
    """Just what the scoring step reads from a loaded run."""

    def __init__(self):
        self.model, self.probe, self.device = None, None, "cpu"
        self.cfg = {"image_size": 8}


def test_train_tune_on_validation_final_sets_core50_uses_the_teaching_gallery(tmp_path, monkeypatch):
    monkeypatch.setattr(common, "embed_images", _fake_embed)
    _core50(tmp_path)
    scored = final_sets.score_test_set(_Run(), "core50", tmp_path, tmp_path / "datasets")
    assert [split.name for split in scored] == ["core50_v1/test"]
    (split,) = scored
    assert split.protocol == "gallery" and len(split.crops) == 8
    assert all(query.hit_at_1 for query in split.retrieval.queries)
    # Lookalike groups are CORe50's kinds of 5 objects: o1 and o2 share one, o6 and o7 another.
    assert {query.group for query in split.retrieval.queries} == {"kind0", "kind1"}
    assert all(query.lookalike_hit for query in split.retrieval.queries)


def test_train_tune_on_validation_final_sets_pods_reports_each_group_and_all(tmp_path, monkeypatch):
    monkeypatch.setattr(common, "embed_images", _fake_embed)
    _pods(tmp_path)
    scored = final_sets.score_test_set(_Run(), "pods", tmp_path, tmp_path / "datasets")
    names = [split.name for split in scored]
    assert names == [*(f"pods_v1/{group}" for group in final_sets.PODS_GROUPS), "pods_v1/test"]
    assert len(scored[-1].crops) == 3 * len(final_sets.PODS_GROUPS)
    # Kinds come from the name before the first underscore: two mugs are lookalikes.
    groups = {query.group for query in scored[0].retrieval.queries}
    assert groups == {"mugs", "shoes"}


def test_train_tune_on_validation_final_sets_refuses_a_gallery_holding_a_query(tmp_path, monkeypatch):
    monkeypatch.setattr(common, "embed_images", _fake_embed)
    _pods(tmp_path)
    lists = tmp_path / "splits/pods_v1"
    (lists / "pose.txt").write_text((lists / "teach.txt").read_text())
    with pytest.raises(ValueError, match="gallery contains query"):
        final_sets.score_test_set(_Run(), "pods", tmp_path, tmp_path / "datasets")
    # CORe50's reader refuses a teaching session in its test list before that.
    _core50(tmp_path / "c")
    lists = tmp_path / "c/splits/core50_v1"
    (lists / "test.txt").write_text((lists / "teach.txt").read_text())
    with pytest.raises(ValueError, match="does not belong"):
        final_sets.score_test_set(_Run(), "core50", tmp_path / "c", tmp_path / "c/datasets")


def _git(root, *args):
    subprocess.run(
        ["git", "-c", "user.name=Evaluation tests", "-c", "user.email=test@example.invalid", *args],
        cwd=root,
        check=True,
        capture_output=True,
    )


@pytest.fixture
def repository(tmp_path, monkeypatch):
    """A clean repository with committed targets, CORe50 lists and one recorded rung 7 run."""
    root = tmp_path / "repo"
    root.mkdir()
    monkeypatch.setattr(common, "ROOT", root)
    monkeypatch.setattr(common, "embed_images", _fake_embed)
    _git(root, "init")
    (root / ".gitignore").write_text("/datasets/\n/runs/\n.evaluation.lock\n")
    (root / "results").mkdir()
    (root / "results/targets.md").write_text("Synthetic target\n")
    _core50(root)
    _git(root, "add", "--all")
    _git(root, "commit", "-m", "fixture")
    run = root / "runs/rung7-seed0"
    run.mkdir(parents=True)
    cfg = {
        "data_dir": "datasets/sop",
        "run_name": "rung7",
        "rung": 7,
        "method": "fine_tune",
        "image_size": 8,
        "backbone": {"name": "dinov3_small", "pretrained": True},
        "label_rule": "sop_product",
        "splits": {"train": "splits/sop_v1/train.txt", "val": "splits/sop_v1/val.txt"},
    }
    (run / "metadata.json").write_text(json.dumps({"config": cfg, "seed": 0}))

    def checked(loaded):  # stands in for reproducing validation with the real model
        loaded.weights_sha256 = "a" * 64

    monkeypatch.setattr(final_sets, "check_model", checked)
    return root, run


def test_train_tune_on_validation_final_sets_record_one_use_per_seed(repository):
    root, run = repository
    reports = final_sets.evaluate_test_set(run, "core50", repository=root)
    assert [report["test_set"] for report in reports] == ["core50_v1/test"]
    assert reports[0]["is_test"] and reports[0]["metrics"][0]["value"] == 1.0
    with (root / "results/test_set_uses.csv").open() as file:
        rows = list(csv.DictReader(file))
    assert [(row["rung"], row["test_set"], row["seed"]) for row in rows] == [("7", "core50_v1/test", "0")]
    _git(root, "add", "--all")  # each use is committed before the next, as with --final
    _git(root, "commit", "-m", "first use")
    with pytest.raises(ValueError, match="already"):
        final_sets.evaluate_test_set(run, "core50", repository=root)
    assert len((root / "results/test_set_uses.csv").read_text().splitlines()) == 2


def test_train_tune_on_validation_final_sets_need_committed_targets(repository):
    root, run = repository
    (root / "results/targets.md").write_text("Changed after the commit\n")
    with pytest.raises(ValueError, match="clean"):
        final_sets.evaluate_test_set(run, "core50", repository=root)
    assert not (root / "results/test_set_uses.csv").exists()
