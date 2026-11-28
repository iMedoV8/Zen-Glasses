"""LoRA: train two small matrices inside each attention layer instead of the whole model.

A wrapped layer computes ``base(x) + (x @ A.T @ B.T) * (alpha / rank)``. The base layer stays
frozen. ``B`` starts at zero, so before training the model gives exactly the same output as
the unwrapped one. Rank 4, 8 or 16 sets how big ``A`` and ``B`` are.
"""

import math

import torch
from torch import nn


class LoRALinear(nn.Module):
    """A frozen linear layer plus a trainable low-rank update."""

    def __init__(self, base: nn.Linear, rank: int, alpha: float):
        super().__init__()
        self.base = base
        self.base.requires_grad_(False)
        self.scale = alpha / rank
        self.lora_a = nn.Parameter(torch.empty(rank, base.in_features))
        self.lora_b = nn.Parameter(torch.zeros(base.out_features, rank))
        nn.init.kaiming_uniform_(self.lora_a, a=math.sqrt(5))

    @property
    def in_features(self) -> int:
        return self.base.in_features

    @property
    def out_features(self) -> int:
        return self.base.out_features

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        return self.base(x) + (x @ self.lora_a.T @ self.lora_b.T) * self.scale


def apply_lora(backbone: nn.Module, rank: int, alpha: float) -> int:
    """Freeze the backbone and wrap every block's attention ``qkv`` layer. Returns the count."""
    if not hasattr(backbone, "blocks"):
        raise ValueError("LoRA needs a backbone with transformer blocks (not resnet18).")
    backbone.requires_grad_(False)
    for block in backbone.blocks:
        block.attn.qkv = LoRALinear(block.attn.qkv, rank, alpha)
    return len(backbone.blocks)
