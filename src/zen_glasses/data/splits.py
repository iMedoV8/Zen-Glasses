"""Read datasets whose splits list one picture path per line."""

from pathlib import Path

from zen_glasses.common import Crop


def read_split_file(path: Path, data_dir: Path, label_rule: str) -> list[Crop]:
    """List SOP crops with product IDs from the filename before the first underscore."""
    if label_rule != "sop_product":
        raise ValueError("label_rule: expected sop_product")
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
        crops.append(Crop(picture, relative.stem.split("_", 1)[0], path.stem))
    if not crops:
        raise ValueError(f"{path}: split file is empty")
    return crops
