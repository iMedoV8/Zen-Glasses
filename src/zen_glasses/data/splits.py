"""Read datasets whose splits list one picture path per line."""

from pathlib import Path

from zen_glasses.common import Crop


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
            if len(relative.parts) < 3:
                raise ValueError(f"{path}: expected <session>/<object>/<picture>, got {line!r}")
            crops.append(Crop(picture, relative.parts[-2], relative.parts[-3]))
        elif label_rule == "pods_object":
            crops.append(Crop(picture, relative.parts[-2], path.stem))
        else:
            crops.append(Crop(picture, relative.stem.split("_", 1)[0], path.stem))
    if not crops:
        raise ValueError(f"{path}: split file is empty")
    return crops
