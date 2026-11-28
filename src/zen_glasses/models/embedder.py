"""Turn RGB crops into unit-length fingerprints."""

from typing import Protocol, runtime_checkable

import numpy as np
import torch
from PIL import Image
from torch import nn

from zen_glasses.common import embed_images


@runtime_checkable
class Embedder(Protocol):
    name: str
    dim: int

    def embed(self, crops: list[np.ndarray]) -> np.ndarray: ...


class TorchEmbedder:
    def __init__(self, model: nn.Module, *, name: str, dim: int, image_size: int, device) -> None:
        self.name = name
        self.dim = dim
        self.image_size = image_size
        self.device = device
        self.model = model.to(device).eval()

    @torch.inference_mode()
    def embed(self, crops: list[np.ndarray]) -> np.ndarray:
        """Embed a list of RGB uint8 arrays."""
        if not crops:
            return np.empty((0, self.dim), dtype=np.float32)
        return embed_images(
            self.model, [Image.fromarray(crop) for crop in crops], self.image_size, self.device
        )
