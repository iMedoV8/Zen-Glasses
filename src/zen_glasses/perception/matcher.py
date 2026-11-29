"""A model package and its own gallery of the wearer's items."""

from math import isfinite
from pathlib import Path
from typing import Literal

from zen_glasses.models.embedder import Embedder
from zen_glasses.models.package import load_package
from zen_glasses.perception.gallery import Gallery

ModelSlot = Literal["trained", "untrained"]
TrainedBy = Literal["us", "pretrained"]

SLOT_OWNERS = {"trained": "us", "untrained": "pretrained"}


class ObjectMatcher:
    def __init__(self, embedder: Embedder, threshold: float, trained_by: TrainedBy, device: str):
        self.embedder = embedder
        self.gallery = Gallery(embedder.dim)
        self.threshold = threshold
        self.name = embedder.name
        self.trained_by = trained_by
        self.device = str(device)

    @classmethod
    def load(cls, folder: Path, slot: ModelSlot, device) -> "ObjectMatcher":
        embedder, manifest = load_package(folder, device)
        trained_by = manifest["trained_by"]
        if trained_by != SLOT_OWNERS[slot]:
            raise ValueError(f"Wrong trained_by for the {slot} slot.")
        threshold = manifest["threshold"]
        if type(threshold) not in (int, float) or not isfinite(threshold):
            raise ValueError("Expected a finite cosine threshold.")
        return cls(embedder, float(threshold), trained_by, str(device))
