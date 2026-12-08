"""Read datasets whose splits list one picture path per line."""

from pathlib import Path

from zen_glasses.common import Crop

CORE50_TEST_SESSIONS = ("s3", "s7", "s10")


def _core50_role_sessions(list_name: str):
    """The sessions a CORe50 list of this name may hold, from the committed seed-0 draw."""
    from zen_glasses.data.core50 import draw_sessions

    role = {"train.txt": "train", "teach.txt": "teach", "check.txt": "check", "test.txt": "test"}.get(
        list_name
    )
    return None if role is None else set(draw_sessions(0)[role])


def read_split_file(path: Path, data_dir: Path, label_rule: str) -> list[Crop]:
    """List the pictures of a split file with their labels.

    sop_product: the product ID is the filename before the first underscore.
    core50_object: the object is the parent folder (o1..o50), the session the one above (s1..s11).
    pods_object: the object is the parent folder. PODS is a final test only; configs cannot name it.
    """
    if label_rule not in ("sop_product", "core50_object", "pods_object"):
        raise ValueError("label_rule: expected sop_product, core50_object or pods_object")
    path = Path(path)
    root = Path(data_dir).resolve()
    crops = []
    for line in path.read_text(encoding="utf-8").splitlines():
        if not (line := line.strip()):
            continue
        relative = Path(line)
        if relative.is_absolute() or ".." in relative.parts:
            raise ValueError(f"{path}: expected a relative path inside the dataset, got {line!r}")
        picture = root / relative
        if not picture.resolve().is_relative_to(root):
            raise ValueError(f"{path}: picture is outside the dataset: {line}")
        if not picture.is_file():
            raise ValueError(f"{path}: missing picture {line} (looked in {root})")
        if label_rule == "core50_object":
            if len(relative.parts) != 3:
                raise ValueError(f"{path}: expected <session>/<object>/<picture>, got {line!r}")
            session = relative.parts[0]
            # Decision 24: sessions 3, 7 and 10 are the test set, read only from a list named test.txt.
            if session in CORE50_TEST_SESSIONS and path.name != "test.txt":
                raise ValueError(f"{path}: lists a picture from CORe50 test session {session}")
            if any(part.is_symlink() for part in (picture, picture.parent, picture.parent.parent)):
                raise ValueError(f"{path}: CORe50 pictures may not be links: {line}")
            if picture.stat().st_nlink != 1:
                raise ValueError(f"{path}: CORe50 pictures may not be hard links: {line}")
            allowed = _core50_role_sessions(path.name)
            if allowed is not None and session not in allowed:
                raise ValueError(
                    f"{path}: session {session} does not belong in {path.name} (Decision 24 draw)"
                )
            crops.append(Crop(picture, relative.parts[1], session))
        elif label_rule == "pods_object":
            crops.append(Crop(picture, relative.parts[-2], path.stem))
        else:
            crops.append(Crop(picture, relative.stem.split("_", 1)[0], path.stem))
    if not crops:
        raise ValueError(f"{path}: split file is empty")
    return crops
