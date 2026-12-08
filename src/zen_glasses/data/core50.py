"""CORe50 lists for the moved-item check and rung 8 (Decision 24, training for moved items).

CORe50 films 50 objects in 11 sessions (places). The files are laid out as
``<data_dir>/s<N>/o<M>/C_<NN>_<MM>_<FFF>.png``. Sessions 3, 7 and 10 are the test set. From the
other 8, one check session is drawn with seed 0; the other 7 train rung 8, and one of them, also
drawn with seed 0, is the teaching session whose pictures form the gallery.

Each object has about 300 near-identical frames per session, so (the team lead's choice, 8
December 2026) the lists keep every 5th frame, and the gallery keeps 10 evenly spaced frames per
object. The lists are written once, after the download, and never edited (a change makes v2).
CORe50 shows hands, not faces, but every chosen picture still goes through the YuNet face check
(training and data section 4): a picture with a face, or whose check fails, is left out.

    uv run python -m zen_glasses.data.core50 --write-lists
"""

import argparse
import json
import random
import re
from pathlib import Path

import numpy as np
from PIL import Image

from zen_glasses.common import IMAGE_EXTS, ROOT

DATA_DIR = ROOT / "datasets/core50/core50_128x128"
SPLIT_DIR = ROOT / "splits/core50_v1"
TEST_SESSIONS = ("s3", "s7", "s10")
ALL_SESSIONS = tuple(f"s{n}" for n in range(1, 12))
OBJECT_COUNT = 50
EVERY = 5
GALLERY_FRAMES = 10
LISTS = ("train", "teach", "check", "test")


def _number(name: str) -> int:
    return int(re.sub(r"\D", "", name) or 0)


def _natural(names):
    return sorted(names, key=lambda name: (_number(name), name))


def draw_sessions(seed: int = 0) -> dict[str, list[str]]:
    """The session draw: test, then the check session, then the teaching session."""
    rng = random.Random(seed)  # noqa: S311 - Reproducible draw, not security.
    others = [s for s in ALL_SESSIONS if s not in TEST_SESSIONS]
    check = rng.choice(others)
    train = [s for s in others if s != check]
    teach = rng.choice(train)
    return {"train": train, "teach": [teach], "check": [check], "test": list(TEST_SESSIONS)}


def _frames(folder: Path) -> list[Path]:
    return [p for p in folder.iterdir() if p.is_file() and p.suffix.lower() in IMAGE_EXTS]


def _sorted_frames(folder: Path) -> list[Path]:
    return sorted(_frames(folder), key=lambda p: (_number(p.stem.rsplit("_", 1)[-1]), p.name))


def every_fifth(frames: list[Path]) -> list[Path]:
    return frames[::EVERY]


def evenly_spaced(frames: list[Path], count: int = GALLERY_FRAMES) -> list[Path]:
    if len(frames) <= count:
        return list(frames)
    picks = sorted({int(i) for i in np.round(np.linspace(0, len(frames) - 1, count))})
    return [frames[i] for i in picks]


def _without_faces(frames, finds_face, faces):
    kept = []
    for frame in frames:
        try:
            with Image.open(frame) as picture:
                found = finds_face(frame, picture.convert("RGB"))
        except Exception:  # noqa: BLE001 - A picture whose check cannot run is left out (deny).
            faces["dropped_failed"] += 1
            continue
        if found:
            faces["dropped_face"] += 1
            continue
        kept.append(frame)
    return kept


def build_lists(
    data_dir: Path, *, finds_face, object_count: int = OBJECT_COUNT, seed: int = 0, faces: dict | None = None
) -> dict[str, list[str]]:
    """The four lists as relative posix paths, sorted. Fails if a folder is missing.

    finds_face(path, picture) -> bool checks each chosen picture; one with a face is left out.
    """
    data_dir = Path(data_dir)
    draw = draw_sessions(seed)
    faces = faces if faces is not None else {}
    faces.update(dropped_face=0, dropped_failed=0)
    lists = {}
    for name in LISTS:
        rows = []
        for session in draw[name]:
            for obj in range(1, object_count + 1):
                folder = data_dir / session / f"o{obj}"
                if not folder.is_dir() or folder.is_symlink():
                    raise FileNotFoundError(f"CORe50 folder missing: {session}/o{obj} (looked in {data_dir})")
                frames = _sorted_frames(folder)
                if not frames:
                    raise FileNotFoundError(f"CORe50 folder has no pictures: {session}/o{obj}")
                if name == "teach":
                    chosen = evenly_spaced(_without_faces(frames, finds_face, faces))
                else:
                    chosen = _without_faces(every_fifth(frames), finds_face, faces)
                rows += [p.relative_to(data_dir).as_posix() for p in chosen]
        lists[name] = sorted(rows)
    check_no_leaks(lists)
    return lists


def check_no_leaks(lists: dict[str, list[str]]) -> None:
    """train + teach, check and test share no picture; test and check sessions stay in place."""
    groups = {
        "train/teach": set(lists["train"]) | set(lists["teach"]),
        "check": set(lists["check"]),
        "test": set(lists["test"]),
    }
    names = list(groups)
    for i, left in enumerate(names):
        for right in names[i + 1 :]:
            if groups[left] & groups[right]:
                raise ValueError(f"data-no-leaks: {left} and {right} share pictures")
    sessions = {name: {row.split("/", 1)[0] for row in rows} for name, rows in lists.items()}
    for name, found in sessions.items():
        if name != "test" and found & set(TEST_SESSIONS):
            raise ValueError(f"data-no-leaks: {name} uses a test session")
    if sessions["check"] & (sessions["train"] | sessions["teach"] | sessions["test"]):
        raise ValueError("data-no-leaks: the check session appears in another list")


def write_lists(
    data_dir: Path, out: Path, *, finds_face=None, object_count: int = OBJECT_COUNT, seed: int = 0
) -> dict:
    """Write train/teach/check/test.txt and face_check.json into out. Refuses to overwrite a list.

    Without finds_face, the checked YuNet model is loaded; if it fails its check, nothing is written.
    """
    out = Path(out)
    for name in LISTS:
        if (out / f"{name}.txt").exists():
            raise FileExistsError(f"{out / f'{name}.txt'} exists; split lists are never edited (make v2)")
    if finds_face is None:
        from zen_glasses.data.backgrounds import load_face_check

        finds_face = load_face_check()
    faces: dict = {}
    lists = build_lists(data_dir, finds_face=finds_face, object_count=object_count, seed=seed, faces=faces)
    out.mkdir(parents=True, exist_ok=True)
    for name in LISTS:
        (out / f"{name}.txt").write_text("".join(f"{row}\n" for row in lists[name]), encoding="utf-8")
    (out / "face_check.json").write_text(json.dumps(faces, indent=2) + "\n", encoding="utf-8")
    return {name: len(rows) for name, rows in lists.items()}


def write_sessions(path: Path = SPLIT_DIR / "sessions.json") -> None:
    record = {"note": "Drawn with seed 0 before any score (Decision 24).", **draw_sessions(0)}
    Path(path).write_text(json.dumps(record, indent=2) + "\n", encoding="utf-8")


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--write-lists", action="store_true", required=True)
    parser.add_argument("--data-dir", type=Path, default=DATA_DIR)
    parser.add_argument("--out", type=Path, default=SPLIT_DIR)
    args = parser.parse_args(argv)
    counts = write_lists(args.data_dir, args.out)
    for name, count in counts.items():
        print(f"{name:6s} {count:7d} pictures")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
