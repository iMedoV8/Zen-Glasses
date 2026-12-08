"""PODS lists (Decision 24): a final test only, never used for training, search or choosing.

PODS (Sundaram et al., ICLR 2025; MIT licence on its Hugging Face card ``chaenayo/PODS``) has 100
household objects in 5 kinds; its authors keep 70 objects (14 per kind) for test. Each has 3
teaching pictures and queries under four conditions. The card describes these files:

- ``data/train-*.parquet``: the 3 teaching pictures of every object (columns ``image``, ``label``);
- ``data/test-*.parquet``: the query pictures (``data/test_dense-*`` is not used);
- ``pods_info.json``: ``class_to_split`` marks the 30 validation objects ``val``;
- ``pods_image_annos.json``: each picture's ``test_split`` (in_distribution, pose, distractors or
  pose_and_distractors).

This writes the pictures of the 70 test objects and their lists once, after the download:

    uv run python -m zen_glasses.data.pods --extract

If the files differ from that description, it stops and names what it found.
"""

import argparse
import io
import json
import re
from pathlib import Path, PurePosixPath

import pandas as pd
from PIL import Image

from zen_glasses.common import ROOT

SOURCE = ROOT / "datasets/pods/hf"
PICTURES = ROOT / "datasets/pods/pictures"
SPLIT_DIR = ROOT / "splits/pods_v1"
TEST_OBJECTS = 70
TEACH_PER_OBJECT = 3
QUERY_SPLITS = ("in_distribution", "pose", "distractors", "pose_and_distractors")
LISTS = ("teach", *QUERY_SPLITS, "objects")
SAFE_NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,127}")
PICTURE_SUFFIXES = (".png", ".jpg", ".jpeg")


def _safe_name(value, what: str) -> str:
    """Object and picture names become folder and file names, so a hostile file cannot escape."""
    if not isinstance(value, str) or not SAFE_NAME.fullmatch(value) or ".." in value:
        raise ValueError(f"PODS: unsafe {what} name {value!r}")
    return value


def _read(source: Path, pattern: str) -> pd.DataFrame:
    files = sorted((source / "data").glob(pattern))
    if not files:
        raise ValueError(f"PODS: no {pattern} files in {source / 'data'}")
    frame = pd.concat([pd.read_parquet(path) for path in files], ignore_index=True)
    if not {"image", "label"} <= set(frame.columns):
        raise ValueError(f"PODS: expected image and label columns, found columns {list(frame.columns)}")
    return frame


def _key(row, annos: dict) -> str:
    """The picture's name in pods_image_annos.json, from the image's file name."""
    image = row["image"]
    path = image.get("path") if isinstance(image, dict) else None
    for candidate in (
        path,
        PurePosixPath(path).name if path else None,
        PurePosixPath(path).stem if path else None,
    ):
        if candidate and candidate in annos:
            return candidate
    raise ValueError(
        "PODS: cannot match a picture to pods_image_annos.json by its file name "
        f"(columns {list(row.index)}, image fields {list(image) if isinstance(image, dict) else type(image)})"
    )


def _picture_bytes(row) -> bytes:
    data = row["image"].get("bytes") if isinstance(row["image"], dict) else None
    if not data:
        raise ValueError("PODS: a picture has no bytes")
    with Image.open(io.BytesIO(data)) as picture:
        picture.verify()
    return data


def extract(
    source: Path = SOURCE, pictures: Path = PICTURES, out: Path = SPLIT_DIR, *, test_objects=TEST_OBJECTS
):
    """Write the test objects' pictures and lists. Refuses to overwrite a list or a picture."""
    source, pictures, out = Path(source), Path(pictures), Path(out)
    for name in LISTS:
        if (out / f"{name}.txt").exists() or (out / f"{name}.txt").is_symlink():
            raise FileExistsError(f"{out / f'{name}.txt'} exists; split lists are never edited (make v2)")
    info = json.loads((source / "pods_info.json").read_text(encoding="utf-8"))
    annos = json.loads((source / "pods_image_annos.json").read_text(encoding="utf-8"))
    objects = sorted(
        _safe_name(name, "object") for name, split in info["class_to_split"].items() if split != "val"
    )
    if len(objects) != test_objects:
        raise ValueError(f"PODS: expected {test_objects} test objects, found {len(objects)}")
    keep = set(objects)

    rows = {name: [] for name in ("teach", *QUERY_SPLITS)}
    teach = _read(source, "train-*.parquet")
    for _, row in teach[teach["label"].isin(keep)].iterrows():
        rows["teach"].append((row["label"], _key(row, annos), _picture_bytes(row), row["image"].get("path")))
    queries = _read(source, "test-*.parquet")
    for _, row in queries[queries["label"].isin(keep)].iterrows():
        key = _key(row, annos)
        split = annos[key].get("test_split")
        if split not in QUERY_SPLITS or annos[key].get("class") != row["label"]:
            raise ValueError(f"PODS: picture {key} has test_split {split!r} or a different class")
        rows[split].append((row["label"], key, _picture_bytes(row), row["image"].get("path")))
    counts = {}
    for label in objects:
        found = sum(1 for item in rows["teach"] if item[0] == label)
        if found != TEACH_PER_OBJECT:
            raise ValueError(
                f"PODS: object {label} has {found} teaching pictures, expected {TEACH_PER_OBJECT}"
            )

    for split in QUERY_SPLITS:
        missing = sorted(keep - {item[0] for item in rows[split]})
        if missing:
            raise ValueError(f"PODS: split {split} has no pictures of {missing[0]} (incomplete download?)")
    lists = {}
    root = pictures.resolve()
    for split, items in rows.items():
        lists[split] = []
        for label, key, data, path in items:
            suffix = PurePosixPath(path).suffix.lower() if path else ".png"
            if suffix not in PICTURE_SUFFIXES:
                raise ValueError(f"PODS: picture {key!r} is not a PNG or JPEG file")
            stem = _safe_name(PurePosixPath(key).stem, "picture")
            relative = PurePosixPath(split, _safe_name(label, "object"), stem + suffix)
            target = pictures / relative
            if not target.resolve().is_relative_to(root):
                raise ValueError(f"PODS: picture {relative} would be written outside {pictures}")
            target.parent.mkdir(parents=True, exist_ok=True)
            with target.open("xb") as file:
                file.write(data)
            lists[split].append(relative.as_posix())
        counts[split] = len(lists[split])
    out.mkdir(parents=True, exist_ok=True)
    for split, names in {**lists, "objects": objects}.items():
        with (out / f"{split}.txt").open("x", encoding="utf-8") as file:
            file.write("".join(f"{name}\n" for name in sorted(names)))
    return counts


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--extract", action="store_true", required=True)
    parser.add_argument("--source", type=Path, default=SOURCE)
    parser.add_argument("--pictures", type=Path, default=PICTURES)
    parser.add_argument("--out", type=Path, default=SPLIT_DIR)
    args = parser.parse_args(argv)
    for split, count in extract(args.source, args.pictures, args.out).items():
        print(f"{split:22s} {count:6d} pictures")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
