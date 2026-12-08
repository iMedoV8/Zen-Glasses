"""Filter the room photos for rung 7's background swap (Decision 24): no person, no face.

On the laptop, before any use or upload: every photo where YOLO-World finds a person or YuNet
finds a face is dropped, and so is every photo that cannot be opened or where either check fails
to run. If a model file fails its check, nothing is kept. Only the list of kept files and the
counts are saved; contact sheets of 100 small pictures are made so the team lead can look at every
kept photo and remove by hand any with a person, a face, a reflection or a personal screen.

    uv run python -m zen_glasses.data.backgrounds --source datasets/backgrounds
    # after deleting lines from splits/backgrounds_v1/kept.txt by hand:
    uv run python -m zen_glasses.data.backgrounds --source datasets/backgrounds --recount
"""

import argparse
import hashlib
import json
import os
import stat
from collections.abc import Callable
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageDraw

from zen_glasses.common import IMAGE_EXTS, ROOT

SOURCE = ROOT / "datasets/backgrounds"
OUT = ROOT / "splits/backgrounds_v1"
SHEETS = ROOT / "datasets/backgrounds/contact_sheets"
YUNET = Path.home() / ".zen-glasses/face-models/yunet/face_detection_yunet_2026may.onnx"
YUNET_SIZE = 229_738
YUNET_SHA256 = "ebafce4e3c118d6554634be5c27ab333b4c047a9a8c3faf1d7cf93101c22f0f0"
PERSON_CONFIDENCE = 0.1  # low on purpose: a doubtful photo is dropped
FACE_SCORE = 0.5
FACE_LONGEST_SIDE = 640
PER_SHEET, THUMB = 100, 96

Check = Callable[[Path, Image.Image], bool]


def load_person_check() -> Check:
    """YOLO-World with the prompt "person" (its weights are checked by perception.detect)."""
    from zen_glasses.perception.detect import Detector

    detector = Detector(["person"])

    def finds_person(path: Path, picture: Image.Image) -> bool:
        frame = cv2.cvtColor(np.asarray(picture), cv2.COLOR_RGB2BGR)
        return bool(detector.detect(frame, conf=PERSON_CONFIDENCE))

    return finds_person


def _checked_model(path: Path) -> bytes:
    try:
        flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0)
        with os.fdopen(os.open(path, flags), "rb") as file:
            if not stat.S_ISREG(os.fstat(file.fileno()).st_mode):
                raise OSError
            data = file.read(YUNET_SIZE + 1)
    except OSError:
        raise ValueError(f"YuNet model could not be opened at {path}.") from None
    if len(data) != YUNET_SIZE or hashlib.sha256(data).hexdigest() != YUNET_SHA256:
        raise ValueError("YuNet model failed its size and SHA-256 check.")
    return data


def load_face_check(path: Path = YUNET) -> Check:
    """OpenCV's YuNet face finder, checked by size and SHA-256 before use."""
    model = _checked_model(Path(path))
    try:
        detector = cv2.FaceDetectorYN.create("onnx", model, b"", (320, 320), FACE_SCORE)
    except cv2.error:
        raise ValueError("YuNet model could not be loaded.") from None

    def finds_face(_path: Path, picture: Image.Image) -> bool:
        scale = min(1.0, FACE_LONGEST_SIDE / max(picture.size))
        if scale < 1:
            picture = picture.resize(
                (max(1, round(picture.width * scale)), max(1, round(picture.height * scale)))
            )
        frame = cv2.cvtColor(np.asarray(picture), cv2.COLOR_RGB2BGR)
        detector.setInputSize((frame.shape[1], frame.shape[0]))
        _, faces = detector.detect(frame)
        return faces is not None and len(faces) > 0

    return finds_face


def _check_sheets_folder(sheets: Path) -> None:
    resolved = Path(sheets).resolve()
    if resolved.is_relative_to(ROOT.resolve()) and not resolved.is_relative_to((ROOT / "datasets").resolve()):
        raise ValueError(
            "The contact sheets must stay out of git: put them under datasets/ or outside the repository."
        )


def list_photos(source: Path, skip: Path | None = None) -> list[Path]:
    """Every picture under source, sorted, without following links or reading hidden files."""
    found = []
    skip = skip.resolve() if skip is not None else None
    for folder, dirs, names in os.walk(source, followlinks=False):
        dirs[:] = sorted(d for d in dirs if not d.startswith(".") and (Path(folder) / d).resolve() != skip)
        for name in names:
            path = Path(folder) / name
            if name.startswith(".") or path.is_symlink() or path.suffix.lower() not in IMAGE_EXTS:
                continue
            found.append(path)
    return sorted(found)


def _open(path: Path) -> Image.Image:
    with Image.open(path) as picture:
        return picture.convert("RGB")


def contact_sheets(photos: list[Path], sheets: Path) -> list[Path]:
    """10 x 10 grids of small pictures, each numbered by its line in kept.txt (from 1)."""
    sheets.mkdir(parents=True, exist_ok=True)
    for old in sheets.glob("contact_sheet_*.jpg"):
        old.unlink()
    written = []
    for start in range(0, len(photos), PER_SHEET):
        sheet = Image.new("RGB", (10 * THUMB, 10 * THUMB), "white")
        draw = ImageDraw.Draw(sheet)
        for offset, path in enumerate(photos[start : start + PER_SHEET]):
            thumb = _open(path)
            thumb.thumbnail((THUMB - 4, THUMB - 14))
            x, y = (offset % 10) * THUMB, (offset // 10) * THUMB
            sheet.paste(thumb, (x + 2, y + 12))
            draw.text((x + 2, y), str(start + offset + 1), fill="black")
        path = sheets / f"contact_sheet_{start // PER_SHEET:03}.jpg"
        sheet.save(path, quality=85)
        written.append(path)
    return written


def filter_backgrounds(
    source: Path = SOURCE,
    out: Path = OUT,
    sheets: Path = SHEETS,
    *,
    finds_person: Check | None = None,
    finds_face: Check | None = None,
) -> dict:
    """Drop photos with a person or a face, or whose check fails; save the kept list and counts."""
    source, out, sheets = Path(source), Path(out), Path(sheets)
    _check_sheets_folder(sheets)
    # A model that cannot be checked or loaded stops everything before any photo is kept.
    finds_person = finds_person or load_person_check()
    finds_face = finds_face or load_face_check()
    counts = {"seen": 0, "dropped_person": 0, "dropped_face": 0, "dropped_failed": 0, "kept": 0}
    kept = []
    for path in list_photos(source, skip=sheets):
        counts["seen"] += 1
        try:
            picture = _open(path)
            if finds_person(path, picture):
                counts["dropped_person"] += 1
                continue
            if finds_face(path, picture):
                counts["dropped_face"] += 1
                continue
        except Exception:  # noqa: BLE001 - A photo whose check cannot run is dropped (deny).
            counts["dropped_failed"] += 1
            continue
        kept.append(path)
    counts["kept"] = len(kept)
    contact_sheets(kept, sheets)  # first: a failure here must not leave a new, unreviewable list
    out.mkdir(parents=True, exist_ok=True)
    (out / "kept.txt").write_text(
        "".join(f"{p.relative_to(source).as_posix()}\n" for p in kept), encoding="utf-8"
    )
    (out / "counts.json").write_text(json.dumps(counts, indent=2) + "\n", encoding="utf-8")
    return counts


def recount(source: Path = SOURCE, out: Path = OUT) -> dict:
    """After the hand review: check every listed photo still exists and update the counts."""
    source, out = Path(source), Path(out)
    names = [
        line.strip() for line in (out / "kept.txt").read_text(encoding="utf-8").splitlines() if line.strip()
    ]
    for name in names:
        if not (source / name).is_file():
            raise FileNotFoundError(f"kept.txt lists {name}, which is not in {source}")
    counts = json.loads((out / "counts.json").read_text(encoding="utf-8"))
    by_filter = counts.get("kept_by_filter", counts["kept"])
    counts.update(kept_by_filter=by_filter, kept=len(names), removed_by_hand=by_filter - len(names))
    (out / "counts.json").write_text(json.dumps(counts, indent=2) + "\n", encoding="utf-8")
    return counts


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--source", type=Path, default=SOURCE)
    parser.add_argument("--out", type=Path, default=OUT)
    parser.add_argument("--sheets", type=Path, default=SHEETS)
    parser.add_argument("--recount", action="store_true")
    args = parser.parse_args(argv)
    counts = (
        recount(args.source, args.out)
        if args.recount
        else filter_backgrounds(args.source, args.out, args.sheets)
    )
    print(json.dumps(counts, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
