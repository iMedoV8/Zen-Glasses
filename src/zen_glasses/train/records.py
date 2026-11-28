"""Record the settings, software and crops used by a training run."""

import hashlib
import json
import platform
import shutil
import subprocess
from contextlib import suppress
from datetime import UTC, datetime
from importlib.metadata import version
from pathlib import Path

from zen_glasses.common import ROOT


def split_fingerprint(paths: list[Path], root: Path) -> str:
    """Hash sorted relative paths and file sizes, without opening image contents."""
    digest = hashlib.sha256()
    for path in sorted(path.relative_to(root).as_posix() for path in paths):
        line = json.dumps([path, (root / path).stat().st_size]) + "\n"
        digest.update(line.encode("utf-8"))
    return digest.hexdigest()


def _git_commit() -> str:
    if git := shutil.which("git"):
        with suppress(OSError, subprocess.CalledProcessError):
            return (
                subprocess.run(  # noqa: S603 - Resolved Git executable and fixed arguments.
                    [git, "rev-parse", "HEAD"], cwd=ROOT, check=True, capture_output=True, text=True
                ).stdout.strip()
                or "unknown"
            )
    return "unknown"


def write_run_metadata(run_dir: Path, cfg: dict, device, splits: dict[str, list[Path]]) -> dict:
    """Save the run metadata and return the record."""
    root = Path(cfg["data_dir"])
    metadata = {
        "config": {key: value for key, value in cfg.items() if key not in ("run_dir", "objects_by_id")},
        "seed": cfg["training"]["seed"],
        "git_commit": _git_commit(),
        "versions": {
            "python": platform.python_version(),
            **{package: version(package) for package in ("torch", "torchvision", "timm", "numpy")},
        },
        "device": str(device),
        "started_at": datetime.now(UTC).isoformat().replace("+00:00", "Z"),
        "splits": {
            name: {"crops": len(paths), "sha256": split_fingerprint(paths, root)}
            for name, paths in splits.items()
        },
    }
    (run_dir / "metadata.json").write_text(json.dumps(metadata, indent=2) + "\n")
    return metadata
