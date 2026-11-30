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

FROZEN_BACKBONE_SEED = 0


def split_fingerprint(paths: list[Path], root: Path) -> str:
    """Hash sorted relative paths and file sizes, without opening image contents."""
    digest = hashlib.sha256()
    for path in sorted(path.relative_to(root).as_posix() for path in paths):
        line = json.dumps([path, (root / path).stat().st_size]) + "\n"
        digest.update(line.encode("utf-8"))
    return digest.hexdigest()


def git_commit(root=ROOT) -> str:
    if git := shutil.which("git"):
        with suppress(OSError, subprocess.CalledProcessError):
            return (
                subprocess.run(  # noqa: S603 - Resolved Git executable and fixed arguments.
                    [git, "rev-parse", "HEAD"], cwd=root, check=True, capture_output=True, text=True
                ).stdout.strip()
                or "unknown"
            )
    return "unknown"


def software_versions() -> dict[str, str]:
    return {
        "python": platform.python_version(),
        **{package: version(package) for package in ("torch", "torchvision", "timm", "numpy")},
    }


def write_run_metadata(
    run_dir: Path,
    cfg: dict,
    device,
    splits: dict[str, list[Path]],
    *,
    fingerprint_crops: bool = False,
    record_test: bool = True,
) -> dict:
    """Save the run metadata and return the record. record_test=False never opens the test split."""
    root = Path(cfg["data_dir"])
    split_records = {}
    sources = splits if fingerprint_crops else cfg["splits"]
    for name, source in sources.items():
        if name == "test" and not record_test:
            continue
        if isinstance(source, str):
            contents = (ROOT / source).read_bytes()
            count = sum(bool(line.strip()) for line in contents.splitlines())
            fingerprint = hashlib.sha256(contents).hexdigest()
        else:
            paths = splits[name]
            count, fingerprint = len(paths), split_fingerprint(paths, root)
        split_records[name] = {"crops": count, "sha256": fingerprint}

    method = cfg.get("method", "fine_tune")
    seed = FROZEN_BACKBONE_SEED
    if method == "fine_tune":
        seed = cfg["training"]["seed"]
    elif method == "linear_probe":
        seed = cfg["probe"]["seed"]
    metadata = {
        "config": {key: value for key, value in cfg.items() if key not in ("run_dir", "objects_by_id")},
        "seed": seed,
        "git_commit": git_commit(),
        "versions": software_versions(),
        "device": str(device),
        "started_at": datetime.now(UTC).isoformat().replace("+00:00", "Z"),
        "splits": split_records,
    }
    (run_dir / "metadata.json").write_text(json.dumps(metadata, indent=2) + "\n")
    return metadata
