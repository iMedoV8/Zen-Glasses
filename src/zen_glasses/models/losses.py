"""Triplet loss for the item fingerprints."""

import torch
import torch.nn.functional as F


def batch_hard_triplet_loss(emb: torch.Tensor, labels: torch.Tensor, margin: float) -> torch.Tensor:
    """For every image in the batch: take its *farthest* same-object image and its *closest*
    different-object image, and push them apart by at least `margin`.

    loss = max(0, d(anchor, hardest positive) - d(anchor, hardest negative) + margin)
    """
    sim = emb @ emb.T
    dist = torch.sqrt(torch.clamp(2 - 2 * sim, min=1e-12))  # distance between unit vectors
    same = labels[:, None] == labels[None, :]
    eye = torch.eye(len(labels), dtype=torch.bool, device=emb.device)
    hardest_pos = (dist * (same & ~eye)).max(dim=1).values
    hardest_neg = dist.masked_fill(same, float("inf")).min(dim=1).values
    return F.relu(hardest_pos - hardest_neg + margin).mean()
