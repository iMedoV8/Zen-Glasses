"""Background filter for rung 7 (Decision 24): no photo with a person or a face is kept."""

import json

import pytest
from PIL import Image


def _photos(root, names):
    root.mkdir(parents=True, exist_ok=True)
    for name in names:
        (root / name).parent.mkdir(parents=True, exist_ok=True)
        Image.new("RGB", (20, 10), "gray").save(root / name)


def _run(tmp_path, *, person=lambda path, picture: False, face=lambda path, picture: False, names=None):
    from zen_glasses.data.backgrounds import filter_backgrounds

    source = tmp_path / "datasets" / "rooms"
    _photos(source, names or ["a.jpg", "b.jpg", "sub/c.png", "d.jpg"])
    out, sheets = tmp_path / "lists", tmp_path / "datasets" / "sheets"
    counts = filter_backgrounds(source, out, sheets, finds_person=person, finds_face=face)
    return source, out, sheets, counts


def test_data_public_sets_background_filter_drops_people_faces_and_failures(tmp_path):
    def person(path, picture):
        return path.name == "a.jpg"

    def face(path, picture):
        if path.name == "d.jpg":
            raise RuntimeError("model failed")
        return path.name == "b.jpg"

    source, out, sheets, counts = _run(tmp_path, person=person, face=face)
    assert (out / "kept.txt").read_text().splitlines() == ["sub/c.png"]
    assert counts == {"seen": 4, "dropped_person": 1, "dropped_face": 1, "dropped_failed": 1, "kept": 1}
    assert json.loads((out / "counts.json").read_text()) == counts
    assert sorted(p.name for p in out.iterdir()) == ["counts.json", "kept.txt"]
    assert [p.name for p in sheets.iterdir()] == ["contact_sheet_000.jpg"]


def test_data_public_sets_background_filter_drops_unreadable_photos(tmp_path):
    from zen_glasses.data.backgrounds import filter_backgrounds

    source = tmp_path / "datasets" / "rooms"
    _photos(source, ["good.jpg"])
    (source / "broken.jpg").write_bytes(b"not a picture")
    counts = filter_backgrounds(
        source,
        tmp_path / "lists",
        tmp_path / "datasets" / "sheets",
        finds_person=lambda *a: False,
        finds_face=lambda *a: False,
    )
    assert counts["dropped_failed"] == 1 and counts["kept"] == 1


def test_data_public_sets_background_filter_makes_sheets_of_100(tmp_path):
    names = [f"room_{i:03}.jpg" for i in range(150)]
    _, out, sheets, counts = _run(tmp_path, names=names)
    assert counts["kept"] == 150
    assert sorted(p.name for p in sheets.iterdir()) == ["contact_sheet_000.jpg", "contact_sheet_001.jpg"]


def test_data_public_sets_background_filter_keeps_nothing_when_a_model_fails_its_check(tmp_path):
    from zen_glasses.data import backgrounds

    model = tmp_path / "yunet.onnx"
    model.write_bytes(b"wrong model")
    with pytest.raises(ValueError, match="YuNet"):
        backgrounds.load_face_check(model)


def test_data_public_sets_background_filter_refuses_sheets_in_git(tmp_path):
    from zen_glasses.common import ROOT
    from zen_glasses.data.backgrounds import filter_backgrounds

    source = tmp_path / "rooms"
    _photos(source, ["a.jpg"])
    with pytest.raises(ValueError, match="contact sheets"):
        filter_backgrounds(
            source, tmp_path / "lists", ROOT / "results" / "sheets", finds_person=None, finds_face=None
        )


def test_data_public_sets_background_recount_after_hand_review(tmp_path):
    from zen_glasses.data.backgrounds import recount

    source, out, _, counts = _run(tmp_path)
    kept = (out / "kept.txt").read_text().splitlines()
    (out / "kept.txt").write_text("\n".join(kept[1:]) + "\n")
    new = recount(source, out)
    assert new["kept"] == counts["kept"] - 1 and new["removed_by_hand"] == 1
    assert new["seen"] == counts["seen"]
    (out / "kept.txt").write_text("missing.jpg\n")
    with pytest.raises(FileNotFoundError, match="missing.jpg"):
        recount(source, out)
