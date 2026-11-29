"""A model package and its own gallery of the wearer's items."""

from hashlib import sha256
from json import dumps
from math import isfinite
from pathlib import Path
from typing import Literal

from zen_glasses.models.embedder import Embedder
from zen_glasses.models.package import load_package
from zen_glasses.perception.gallery import Gallery

ModelSlot = Literal["trained", "untrained"]
TrainedBy = Literal["us", "pretrained"]

SLOT_OWNERS = {"trained": "us", "untrained": "pretrained"}


def model_key(manifest: dict) -> str:
    settings = {field: manifest[field] for field in ("weights_sha256", "kind", "image_size", "dim")}
    if settings["kind"] == "embedding_model":
        settings["backbone"] = manifest["backbone"]
        lora = manifest.get("lora")
        settings["lora"] = {"rank": lora["rank"], "alpha": lora["alpha"]} if lora else None
    # unfreeze_blocks only changes training gradients. The loader freezes all parameters.
    return sha256(dumps(settings, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


class ObjectMatcher:
    def __init__(
        self, embedder: Embedder, threshold: float, trained_by: TrainedBy, device: str, model_key: str = ""
    ):
        self.embedder = embedder
        self.gallery = Gallery(embedder.dim)
        self.threshold = threshold
        self.name = embedder.name
        self.trained_by = trained_by
        self.device = str(device)
        self.model_key = model_key

    @classmethod
    def load(cls, folder: Path, slot: ModelSlot, device) -> "ObjectMatcher":
        embedder, manifest = load_package(folder, device)
        trained_by = manifest["trained_by"]
        if trained_by != SLOT_OWNERS[slot]:
            raise ValueError(f"Wrong trained_by for the {slot} slot.")
        threshold = manifest["threshold"]
        if type(threshold) not in (int, float) or not isfinite(threshold):
            raise ValueError("Expected a finite cosine threshold.")
        return cls(embedder, float(threshold), trained_by, str(device), model_key(manifest))
