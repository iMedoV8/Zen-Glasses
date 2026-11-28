from pathlib import Path

import pytest

from zen_glasses.data.splits import read_split_file


def test_split_file_reads_sop_products_and_skips_blank_lines(tmp_path):
    paths = [
        "bicycle_final/111085122871_0.JPG",
        "bicycle_final/111085122871_1.JPG",
        "chair_final/222_0.JPG",
    ]
    for relative in paths:
        picture = tmp_path / relative
        picture.parent.mkdir(exist_ok=True)
        picture.touch()
    split = tmp_path / "val.txt"
    split.write_text("\n\n".join(paths) + "\n\n")

    crops = read_split_file(split, tmp_path, "sop_product")

    assert [crop.path for crop in crops] == [tmp_path / relative for relative in paths]
    assert [crop.object_id for crop in crops] == ["111085122871", "111085122871", "222"]
    assert [crop.session for crop in crops] == ["val"] * 3


def test_split_file_names_the_missing_picture(tmp_path):
    split = tmp_path / "train.txt"
    split.write_text("chair_final/222_0.JPG\n")

    with pytest.raises(ValueError, match=r"chair_final/222_0\.JPG"):
        read_split_file(split, tmp_path, "sop_product")


@pytest.mark.parametrize("line", ["chair_final/../222_0.JPG", "/outside/222_0.JPG"])
def test_split_file_rejects_paths_outside_dataset(tmp_path, line):
    split = tmp_path / "train.txt"
    split.write_text(line + "\n")
    (tmp_path / "chair_final").mkdir()
    (tmp_path / Path(line).name).touch()

    with pytest.raises(ValueError, match="relative path|outside"):
        read_split_file(split, tmp_path, "sop_product")


def test_split_file_rejects_a_link_outside_dataset(tmp_path):
    dataset = tmp_path / "dataset"
    dataset.mkdir()
    outside = tmp_path / "222_0.JPG"
    outside.touch()
    (dataset / outside.name).symlink_to(outside)
    split = tmp_path / "train.txt"
    split.write_text(outside.name + "\n")

    with pytest.raises(ValueError, match="outside"):
        read_split_file(split, dataset, "sop_product")


def test_split_file_rejects_an_empty_file(tmp_path):
    split = tmp_path / "val.txt"
    split.write_text("\n \n")

    with pytest.raises(ValueError, match=r"val\.txt.*empty"):
        read_split_file(split, tmp_path, "sop_product")
