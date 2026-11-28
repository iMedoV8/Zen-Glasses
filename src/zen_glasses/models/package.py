"""Load a verified model package for the brain: frozen (dinov3-frozen or dinov2-frozen) or trained by us (zen-ft)."""

import hashlib
import json
from pathlib import Path

from safetensors.torch import load_file

from zen_glasses.models.backbones import build_backbone
from zen_glasses.models.embedder import TorchEmbedder
from zen_glasses.models.embedding import EmbeddingModel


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
    if manifest["kind"] == "embedding_model":
        # A model we trained (zen-ft): backbone, head and LoRA if any.
        model = EmbeddingModel(
            name=manifest["backbone"],
            pretrained=False,
            image_size=size,
            embed_dim=manifest["dim"],
            unfreeze_blocks=manifest["unfreeze_blocks"],
            lora=manifest.get("lora"),
        )
        dim = manifest["dim"]
    else:
        # A frozen backbone (dinov2-frozen); task 102 stored the backbone name in "kind".
        model = build_backbone(manifest["kind"], pretrained=False, image_size=size)
        dim = model.num_features
        if dim != manifest["dim"]:
            raise ValueError("Package dim does not match the backbone")
    model.load_state_dict(load_file(weights, device="cpu"))
    model.requires_grad_(False)
    embedder = TorchEmbedder(model, name=manifest["name"], dim=dim, image_size=size, device=device)
    return embedder, manifest
