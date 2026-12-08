"""Record the settings, software and crops used by a training run."""

import hashlib
import json
import os
import platform
import re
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


def git_commit(root=None) -> str:
    root = ROOT if root is None else Path(root)
    if not (root / ".git").exists():
        with suppress(OSError):
            stamp = (root / "COMMIT").read_bytes()
            if re.fullmatch(rb"[0-9a-f]{40}\n?", stamp):
                return stamp.decode("ascii").rstrip("\n")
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


def _read_cloud_record(path: str) -> dict:
    cloud = json.loads(Path(path).read_text(encoding="utf-8"))
    fields = ("image", "instance_type", "gpu_name", "cuda_version", "code_sha256", "pictures_sha256")
    extra_fields = {"native_bf16", "gpu_memory_bytes", "starting_weights"}
    # Rung 7 and 8 jobs also record their extra package (Decision 24); older records have none.
    optional = {"extra_sha256"} if isinstance(cloud, dict) and "extra_sha256" in cloud else set()
    if (
        not isinstance(cloud, dict)
        or set(cloud) != set(fields) | extra_fields | optional
        or any(not isinstance(cloud[key], str) or not cloud[key] for key in fields)
    ):
        raise ValueError("Invalid cloud run record.")
    weights = cloud.get("starting_weights")
    if (
        cloud.get("native_bf16") is not True
        or type(cloud.get("gpu_memory_bytes")) is not int
        or cloud["gpu_memory_bytes"] <= 0
        or not isinstance(weights, dict)
        or set(weights) != {"repository", "filename", "sha256"}
        or any(not isinstance(value, str) or not value for value in weights.values())
    ):
        raise ValueError("Invalid cloud GPU or starting weights record.")
    if not re.fullmatch(r"[^\s@]+@sha256:[0-9a-f]{64}", cloud["image"]) or any(
        not re.fullmatch(r"[0-9a-f]{64}", value)
        for value in (
            cloud["code_sha256"],
            cloud["pictures_sha256"],
            weights["sha256"],
            *(cloud.get(k) for k in optional),
        )
    ):
        raise ValueError("Invalid SHA-256 in the cloud run record.")
    return cloud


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
    if "ZG_CLOUD_RECORD" in os.environ:
        metadata["cloud"] = _read_cloud_record(os.environ["ZG_CLOUD_RECORD"])
    (run_dir / "metadata.json").write_text(json.dumps(metadata, indent=2) + "\n")
    return metadata
