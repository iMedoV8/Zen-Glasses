import csv
import shutil

import numpy as np
import pytest

from zen_glasses.train.animation import make_animation

OBJECTS = [
    {"id": "bottle_a", "name": "Bottle A", "group": "bottles"},
    {"id": "bottle_b", "name": "Bottle B", "group": "bottles"},
    {"id": "charger_a", "name": "Charger A", "group": "chargers"},
    {"id": "charger_b", "name": "Charger B", "group": "chargers"},
]


def _fake_run(run_dir, epochs=3, per_item=6):
    """Snapshots where each item's pictures move from a shared cloud to their own spot."""
    rng = np.random.default_rng(0)
    labels = np.repeat([o["id"] for o in OBJECTS], per_item)
    centres = {o["id"]: rng.normal(size=8) for o in OBJECTS}
    shared = rng.normal(size=8)
    snapshots = {"labels": labels}
    rows = []
    for epoch in range(epochs):
        t = epoch / (epochs - 1)
        points = np.stack(
            [(1 - t) * shared + t * centres[label] + 0.05 * rng.normal(size=8) for label in labels]
        )
        snapshots[f"epoch_{epoch:03d}"] = points / np.linalg.norm(points, axis=1, keepdims=True)
        rows.append({"epoch": epoch, "loss": "" if epoch == 0 else 0.5, "val_recall_at_1": 0.3 + 0.2 * epoch})
    run_dir.mkdir(parents=True)
    np.savez_compressed(run_dir / "snapshots.npz", **snapshots)
    with (run_dir / "log.csv").open("w", newline="") as log:
        writer = csv.DictWriter(log, fieldnames=["epoch", "loss", "val_recall_at_1"])
        writer.writeheader()
        writer.writerows(rows)
    return run_dir


def test_animation_writes_gif_figure_and_separation(tmp_path):
    run_dir = _fake_run(tmp_path / "run")
    outputs = make_animation({"objects": OBJECTS}, run_dir)

    for key in ("gif", "figure", "separation"):
        assert outputs[key].is_file() and outputs[key].stat().st_size > 0
    with outputs["separation"].open(newline="") as table:
        rows = list(csv.DictReader(table))
    assert {row["group"] for row in rows} == {"bottles", "chargers"}
    gaps = {(row["group"], int(row["epoch"])): float(row["gap"]) for row in rows}
    assert gaps[("bottles", 2)] > gaps[("bottles", 0)]  # the items move apart

    if shutil.which("ffmpeg"):
        assert outputs["mp4"].is_file() and outputs["mp4"].stat().st_size > 0
    else:
        assert outputs["mp4"] is None


def test_group_option_limits_the_panels(tmp_path):
    run_dir = _fake_run(tmp_path / "run")
    outputs = make_animation({"objects": OBJECTS}, run_dir, group="bottles")
    assert outputs["groups"] == ["bottles"]


def test_unknown_group_is_refused(tmp_path):
    run_dir = _fake_run(tmp_path / "run")
    with pytest.raises(ValueError, match="bottlez"):
        make_animation({"objects": OBJECTS}, run_dir, group="bottlez")


def test_without_groups_it_falls_back_to_all_items(tmp_path):
    run_dir = _fake_run(tmp_path / "run")
    outputs = make_animation({"objects": [{**o, "group": o["id"]} for o in OBJECTS]}, run_dir)
    assert outputs["groups"] == []
    assert outputs["gif"].is_file()
