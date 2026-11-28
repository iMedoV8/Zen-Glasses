"""Load a verified frozen model package for the brain."""

import hashlib
import json
from pathlib import Path

from safetensors.torch import load_file

from zen_glasses.models.backbones import build_backbone
from zen_glasses.models.embedder import TorchEmbedder


def weights_sha256(path: Path) -> str:
    with path.open("rb") as weights:
        return hashlib.file_digest(weights, "sha256").hexdigest()


def load_package(folder: Path, device) -> tuple[TorchEmbedder, dict]:
    """Check weights against the manifest and rebuild the embedder offline."""
    folder = Path(folder).resolve()
    manifest = json.loads((folder / "manifest.json").read_text(encoding="utf-8"))
    relative = Path(manifest["weights"])
    weights = (folder / relative).resolve()
    if relative.is_absolute() or ".." in relative.parts or not weights.is_relative_to(folder):
        raise ValueError("Package weights must be inside the package folder")
    if weights_sha256(weights) != manifest["weights_sha256"]:
        raise ValueError(f"Package weights checksum mismatch: {weights.name}")

    size = manifest["image_size"]
    model = build_backbone(manifest["kind"], pretrained=False, image_size=size)
    if model.num_features != manifest["dim"]:
        raise ValueError("Package dim does not match the backbone")
    model.load_state_dict(load_file(weights, device="cpu"))
    model.requires_grad_(False)
    embedder = TorchEmbedder(
        model, name=manifest["name"], dim=model.num_features, image_size=size, device=device
    )
    return embedder, manifest
