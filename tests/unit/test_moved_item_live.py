from pathlib import Path

import yaml


def test_moved_item_check_config():
    path = Path(__file__).resolve().parents[2] / "configs" / "moved_item_check.yaml"
    config = yaml.safe_load(path.read_text(encoding="utf-8"))
    assert config["places"] == {
        "teach": "teach",
        "teach_again": "teach_again",
        "calibrate": "calibrate",
        "find": "find",
    }
    assert "find" not in config["cutoff_places"]
    assert config["cutoff_places"] == ["teach", "calibrate"]
    assert config["min_taught_pictures"] == 30
    assert config["min_untaught_pictures"] == 10
    assert config["core50"] == {
        "test_sessions": [3, 7, 10],
        "teach": None,
        "teach_again": None,
        "calibrate": None,
        "find": None,
        "untaught": [],
    }


def test_moved_item_four_rows_hand_worked():
    import pytest

    from zen_glasses.evaluate.intervals import wilson_interval
    from zen_glasses.evaluate.moved_item_live import comparison_rows

    before = [
        (0.9, "a", "a"),
        (0.7, "a", "b"),
        (0.6, "a", "a"),
        (0.95, None, "b"),
        (0.65, "b", "untaught"),
    ]
    more_views = [
        (0.9, "a", "a"),
        (0.76, "b", "b"),
        (0.6, "a", "a"),
        (0.95, None, "b"),
        (0.85, "b", "untaught"),
    ]
    manifest = {"threshold": 0.75, "package_threshold": 0.8, "trained_by": "us"}
    rows = comparison_rows("tiny", manifest, before, more_views, 0.65)
    assert [
        (
            row["row"],
            row["cutoff"],
            row["recall_at_1"],
            row["named_right"],
            row["named_wrong"],
            row["not_named"],
            row["untaught_named"],
        )
        for row in rows
    ] == [
        ("before", 0.8, 2 / 4, 1, 0, 3, 0),
        ("views_only", 0.8, 3 / 4, 1, 0, 3, 1),
        ("cutoff_only", 0.65, 2 / 4, 1, 1, 2, 1),
        ("after", 0.65, 3 / 4, 2, 0, 2, 1),
    ]
    for row in rows:
        assert row["model"] == "tiny" and row["trained_by"] == "trained by us"
        assert row["taught_pictures"] == 4 and row["untaught_pictures"] == 1
    after = rows[-1]
    assert after["recall_at_1_low"] == pytest.approx(wilson_interval(3, 4)[0])
    assert after["named_right_share_high"] == pytest.approx(wilson_interval(2, 4)[1])
    assert after["untaught_named_share_low"] == pytest.approx(wilson_interval(1, 1)[0])


def _live_trial(tmp_path, monkeypatch):
    import numpy as np
    from PIL import Image

    from zen_glasses.evaluate import moved_item_live as moved_item
    from zen_glasses.perception.matcher import ObjectMatcher

    class EmbedColours:
        dim = 3
        name = "fake"

        def embed(self, crops):
            return np.asarray([crop[0, 0] for crop in crops], dtype=np.float32)

    def load(folder, device):
        model = ObjectMatcher(EmbedColours(), 0.5, "pretrained", device)
        return model, {"trained_by": "pretrained", "threshold": 0.5, "weights_sha256": "fake-sha"}

    monkeypatch.setattr(moved_item, "load_matcher", load)
    monkeypatch.setattr(moved_item, "git_commit", lambda: "test-commit")
    data = tmp_path / "pictures"
    for place, label, colour in [
        ("teach", "bottle", (255, 0, 0)),
        ("teach_again", "bottle", (100, 255, 0)),
        ("calibrate", "bottle", (255, 0, 100)),
        ("calibrate", "untaught", (0, 255, 0)),
        ("find", "bottle", (100, 255, 0)),
        ("find", "untaught", (255, 0, 0)),
    ]:
        folder = data / place / label
        folder.mkdir(parents=True)
        Image.new("RGB", (8, 8), colour).save(folder / "001.png")

    config = tmp_path / "config.yaml"
    config.write_text(
        "places: {teach: teach, teach_again: teach_again, calibrate: calibrate, find: find}\n"
        "cutoff_places: [teach, calibrate]\nmin_taught_pictures: 1\nmin_untaught_pictures: 1\n"
    )
    results = tmp_path / "results"
    args = [
        "--config",
        str(config),
        "--package",
        "fake-package",
        "--pictures",
        str(data),
        "--results",
        str(results),
    ]
    return args, results, data


def test_moved_item_repeatable(tmp_path, monkeypatch):
    import csv
    import json
    from math import hypot

    import pytest

    from zen_glasses.evaluate.moved_item_live import main

    args, results, _ = _live_trial(tmp_path, monkeypatch)
    main(args)
    output = {path.name: path.read_bytes() for path in results.iterdir()}
    main(args)
    assert {path.name: path.read_bytes() for path in results.iterdir()} == output

    (table,) = results.glob("moved_item_live_*.csv")
    with table.open(newline="") as file:
        rows = list(csv.DictReader(file))
    assert [row["trained_by"] for row in rows] == ["pretrained"] * 4
    camera_cutoff = 255 / hypot(255, 100)
    assert [float(row["cutoff"]) for row in rows] == pytest.approx([0.5, 0.5, camera_cutoff, camera_cutoff])
    assert [int(row["named_right"]) for row in rows] == [0, 1, 0, 1]
    note = json.loads(table.with_suffix(".json").read_text())
    assert note["commit"] == "test-commit"
    assert note["config"] == str(tmp_path / "config.yaml")
    assert len(note["folder_hash"]) == 64
    assert note["packages"] == [{"name": "fake", "weights_sha256": "fake-sha"}]


def test_moved_item_keeps_package_rows_without_camera_cutoff(tmp_path, monkeypatch):
    import csv

    from zen_glasses.evaluate.moved_item_live import main

    args, results, data = _live_trial(tmp_path, monkeypatch)
    (data / "calibrate/untaught/001.png").unlink()
    main(args)
    (table,) = results.glob("moved_item_live_*.csv")
    with table.open(newline="") as file:
        before, views, cutoff_only, after = csv.DictReader(file)
    assert before["cutoff"] == views["cutoff"] == "0.5"
    for row in (cutoff_only, after):
        assert row["cutoff"] == row["named_right"] == ""
        assert "untaught pictures" in row["reason"]


def test_moved_item_record_paths_stay_in_datasets(tmp_path, monkeypatch):
    import pytest

    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[2]))
    from scripts.moved_item_record import close_up_path

    root = tmp_path / "datasets" / "moved_item_live"
    root.mkdir(parents=True)
    expected = root / "teach" / "bottle_a" / "001.jpg"
    assert close_up_path(root, "teach", "bottle_a", 1) == expected.resolve()
    assert close_up_path(root, "find", "untaught", 30).name == "030.jpg"
    for label in ("a/b", "a..b", ".."):
        with pytest.raises(ValueError):
            close_up_path(root, "teach", label, 1)
    with pytest.raises(ValueError, match="datasets"):
        close_up_path(tmp_path / "outside", "teach", "bottle_a", 1)
    with pytest.raises(ValueError):
        close_up_path(root, "../..", "bottle_a", 1)

    outside = tmp_path / "elsewhere"
    outside.mkdir()
    (root / "find").symlink_to(outside, target_is_directory=True)
    with pytest.raises(ValueError, match="datasets"):
        close_up_path(root, "find", "bottle_a", 1)


def test_core50_layout(tmp_path, monkeypatch):
    import csv
    import json

    from PIL import Image

    from zen_glasses.evaluate.moved_item_live import main, read_core50

    args, results, _ = _live_trial(tmp_path, monkeypatch)
    root = tmp_path / "core50"
    sessions = {"teach": "s1", "teach_again": "s2", "calibrate": "s4", "find": "s5"}
    for session in sessions.values():
        for label, colour in [("o1", (255, 0, 0)), ("o5", (0, 255, 0))]:
            folder = root / session / label
            folder.mkdir(parents=True)
            Image.new("RGB", (8, 8), colour).save(folder / "frame.png")

    config = Path(args[1])
    with config.open("a") as file:
        file.write("core50: {test_sessions: [3, 7, 10]}\n")
    entries = read_core50(root, sessions, {"o5"}, [3, 7, 10])
    assert set(entries) == {
        (role, label, root / session / obj / "frame.png")
        for role, session in sessions.items()
        for label, obj in (("o1", "o1"), ("untaught", "o5"))
    }
    main(
        [
            *args[:4],
            "--results",
            str(results),
            "--core50",
            str(root),
            "--teach",
            "s1",
            "--teach-again",
            "s2",
            "--calibrate",
            "s4",
            "--find",
            "s5",
            "--untaught",
            "o5",
        ]
    )
    (table,) = results.glob("moved_item_core50_*.csv")
    with table.open(newline="") as file:
        rows = list(csv.DictReader(file))
    assert [row["untaught_named"] for row in rows] == ["0"] * 4
    assert [row["named_right"] for row in rows] == ["1"] * 4
    note = json.loads(table.with_suffix(".json").read_text())
    assert note["core50"] == {"sessions": sessions, "untaught": ["o5"]}


def test_core50_refuses_test_sessions(tmp_path):
    import pytest

    from zen_glasses.evaluate.moved_item_live import read_core50

    sessions = {"teach": "s1", "teach_again": "s2", "calibrate": "s4", "find": "s5"}
    for role, forbidden in zip(sessions, ["s3", "s7", "s10", "s3"], strict=True):
        with pytest.raises(ValueError, match="s3, s7 and s10 are CORe50 test sessions"):
            read_core50(tmp_path / "missing", {**sessions, role: forbidden}, set(), [3, 7, 10])


def test_core50_missing_folder(tmp_path):
    import pytest

    from zen_glasses.evaluate.moved_item_live import read_core50

    sessions = {"teach": "s1", "teach_again": "s2", "calibrate": "s4", "find": "s5"}
    root = tmp_path / "missing"
    for expected in (root, root / "s1"):
        with pytest.raises(ValueError, match="CORe50 needs the team lead's approval to download") as error:
            read_core50(root, sessions, set(), [3, 7, 10])
        assert str(expected) in str(error.value)
        expected.mkdir()
