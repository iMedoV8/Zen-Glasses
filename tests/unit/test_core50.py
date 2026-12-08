import json
from pathlib import Path

import pytest
from PIL import Image

from zen_glasses.common import ROOT
from zen_glasses.data.splits import read_split_file


def test_data_no_leaks_core50_sessions():
    from zen_glasses.data.core50 import draw_sessions

    saved = json.loads((ROOT / "splits/core50_v1/sessions.json").read_text())
    assert "seed 0" in saved.pop("note")
    assert (
        saved
        == draw_sessions(0)
        == {
            "train": ["s1", "s2", "s4", "s5", "s6", "s8", "s11"],
            "teach": ["s11"],
            "check": ["s9"],
            "test": ["s3", "s7", "s10"],
        }
    )


def test_data_no_leaks_core50_lists(tmp_path):
    from zen_glasses.data.core50 import draw_sessions, write_lists

    data, out = tmp_path / "data", tmp_path / "lists"
    for session in range(1, 12):
        for obj in range(1, 4):
            folder = data / f"s{session}" / f"o{obj}"
            folder.mkdir(parents=True)
            for frame in reversed(range(12)):
                Image.new("RGB", (8, 8)).save(folder / f"C_{session:02}_{obj:02}_{frame:03}.png")

    write_lists(data, out, object_count=3, finds_face=lambda *a: False)
    lists = {name: (out / f"{name}.txt").read_text().splitlines() for name in draw_sessions()}
    for name, rows in lists.items():
        assert rows == sorted(set(rows))
        paths = [Path(row) for row in rows]
        assert {path.parts[0] for path in paths} == set(draw_sessions()[name])
        frames = [0, 1, 2, 4, 5, 6, 7, 9, 10, 11] if name == "teach" else [0, 5, 10]
        for session in draw_sessions()[name]:
            for obj in ("o1", "o2", "o3"):
                assert [
                    int(path.stem.rsplit("_", 1)[-1]) for path in paths if path.parts[:2] == (session, obj)
                ] == frames

    train, teach, check, test = (set(lists[name]) for name in ("train", "teach", "check", "test"))
    assert train & teach
    assert (train | teach).isdisjoint(check | test) and check.isdisjoint(test)
    with pytest.raises(FileExistsError, match="train.txt"):
        write_lists(data, out, object_count=3, finds_face=lambda *a: False)
    assert (out / "train.txt").read_text().splitlines() == lists["train"]

    missing = tmp_path / "missing"
    (data / "s1" / "o3").rename(data / "wrong")
    with pytest.raises(FileNotFoundError, match="s1/o3"):
        write_lists(data, missing, object_count=3, finds_face=lambda *a: False)
    assert not list(missing.glob("*.txt"))


def test_data_no_leaks_core50_object_label_and_session(tmp_path):
    picture = tmp_path / "s11/o50/C_11_50_001.png"
    picture.parent.mkdir(parents=True)
    Image.new("RGB", (8, 8)).save(picture)
    source = tmp_path / "train.txt"
    source.write_text("s11/o50/C_11_50_001.png\n")
    (crop,) = read_split_file(source, tmp_path, "core50_object")
    assert (crop.path, crop.object_id, crop.session) == (picture, "o50", "s11")


def test_data_public_sets_core50_lists_leave_out_faces(tmp_path):
    from zen_glasses.data.core50 import write_lists

    data, out = tmp_path / "data", tmp_path / "lists"
    for session in range(1, 12):
        folder = data / f"s{session}" / "o1"
        folder.mkdir(parents=True)
        for frame in range(12):
            Image.new("RGB", (8, 8)).save(folder / f"C_{session:02}_01_{frame:03}.png")

    def finds_face(path, picture):
        if path.name == "C_01_01_005.png":
            raise RuntimeError("check failed")
        return path.name == "C_01_01_000.png"

    write_lists(data, out, object_count=1, finds_face=finds_face)
    train = (out / "train.txt").read_text().splitlines()
    assert "s1/o1/C_01_01_000.png" not in train and "s1/o1/C_01_01_005.png" not in train
    assert "s1/o1/C_01_01_010.png" in train
    assert json.loads((out / "face_check.json").read_text()) == {"dropped_face": 1, "dropped_failed": 1}
