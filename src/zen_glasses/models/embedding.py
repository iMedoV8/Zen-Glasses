"""The trainable model: a configurable backbone + a small projection head.

We fine-tune only the last few transformer blocks and the head, so it trains on a laptop
and keeps most of what a pretrained model already knows.
"""

from __future__ import annotations

import timm
import torch
import torch.nn as nn
import torch.nn.functional as F


def load_backbone(name: str, pretrained: bool, image_size: int) -> nn.Module:
    """Build the configured model without its classification head."""
    return timm.create_model(name, pretrained=pretrained, num_classes=0, img_size=image_size)


class EmbeddingModel(nn.Module):
    def __init__(
        self, *, name: str, pretrained: bool, image_size: int, embed_dim: int = 128, unfreeze_blocks: int = 2
    ):
        super().__init__()
        self.backbone = load_backbone(name, pretrained, image_size)
        feat_dim = self.backbone.num_features
        self.head = nn.Sequential(
            nn.Linear(feat_dim, 256),
            nn.GELU(),
            nn.Linear(256, embed_dim),
        )
        # Freeze everything, then unfreeze the last few blocks.
        for p in self.backbone.parameters():
            p.requires_grad = False
        if unfreeze_blocks > 0:
            for block in self.backbone.blocks[-unfreeze_blocks:]:
                for p in block.parameters():
                    p.requires_grad = True
            for p in self.backbone.norm.parameters():
                p.requires_grad = True

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        return F.normalize(self.head(self.backbone(x)), dim=1)


def load_trained(run_dir: str, device, *, name: str, pretrained: bool) -> tuple[EmbeddingModel, dict]:
    ckpt = torch.load(f"{run_dir}/best.pt", map_location="cpu", weights_only=True)
    model = EmbeddingModel(
        name=name,
        pretrained=pretrained,
        image_size=ckpt["image_size"],
        embed_dim=ckpt["embed_dim"],
        unfreeze_blocks=ckpt["unfreeze_blocks"],
    )
    model.load_state_dict(ckpt["state_dict"])
    return model.to(device).eval(), ckpt
