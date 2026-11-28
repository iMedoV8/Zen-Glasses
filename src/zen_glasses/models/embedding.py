"""The trainable model: a configurable backbone + a small projection head.

We fine-tune only the last few transformer blocks and the head, so it trains on a laptop
and keeps most of what a pretrained model already knows.
"""

from __future__ import annotations

from pathlib import Path
from typing import Literal

import torch
import torch.nn as nn
import torch.nn.functional as F

from zen_glasses.models.backbones import build_backbone, set_trainable
from zen_glasses.models.lora import apply_lora


def load_backbone(name: str, pretrained: bool, image_size: int) -> nn.Module:
    """Build a backbone through the task 001 interface."""
    return build_backbone(name, pretrained, image_size)


class ProjectionHead(nn.Sequential):
    """Turn backbone features into the requested number of features."""

    def __init__(self, in_dim: int, embed_dim: int):
        super().__init__(
            nn.Linear(in_dim, in_dim),
            nn.BatchNorm1d(in_dim),
            nn.ReLU(),
            nn.Linear(in_dim, embed_dim),
        )


class EmbeddingModel(nn.Module):
    def __init__(
        self,
        *,
        name: str,
        pretrained: bool,
        image_size: int,
        embed_dim: int = 128,
        unfreeze_blocks: int | Literal["all"] = 2,
        lora: dict | None = None,
    ):
        super().__init__()
        self.backbone = build_backbone(name, pretrained, image_size)
        set_trainable(self.backbone, unfreeze_blocks)
        if lora:
            apply_lora(self.backbone, lora["rank"], lora["alpha"])
        self.head = ProjectionHead(self.backbone.num_features, embed_dim)

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        return F.normalize(self.head(self.backbone(x)), dim=1)


def load_trained(run_dir: str | Path, device) -> tuple[EmbeddingModel, dict]:
    """Rebuild the model from the saved weights and settings."""
    ckpt = torch.load(Path(run_dir) / "best.pt", map_location="cpu", weights_only=True)
    if "backbone_name" not in ckpt:
        raise ValueError("This is a task 001 checkpoint. Run training again to create a new checkpoint.")
    model = EmbeddingModel(
        name=ckpt["backbone_name"],
        pretrained=False,
        image_size=ckpt["image_size"],
        embed_dim=ckpt["embed_dim"],
        unfreeze_blocks=ckpt["unfreeze_blocks"],
        lora=ckpt.get("lora"),
    )
    model.load_state_dict(ckpt["state_dict"])
    return model.to(device).eval(), ckpt
