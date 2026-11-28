"""Triplet loss for the item fingerprints."""

import torch
import torch.nn.functional as F


def _unit_distance(similarity: torch.Tensor) -> torch.Tensor:
    return torch.sqrt(torch.clamp(2 - 2 * similarity, min=1e-12))


@torch.no_grad()
def hardest_pairs(emb: torch.Tensor, labels: torch.Tensor) -> tuple[torch.Tensor, torch.Tensor, torch.Tensor]:
    """Find each valid anchor's farthest same-item and closest different-item picture."""
    same = labels[:, None] == labels[None, :]
    eye = torch.eye(len(labels), dtype=torch.bool, device=emb.device)
    positives = same & ~eye
    negatives = ~same
    anchors = (positives.any(dim=1) & negatives.any(dim=1)).nonzero().flatten()
    if not len(anchors):
        return anchors, anchors, anchors

    dist = _unit_distance(emb @ emb.T)
    positive = dist.masked_fill(~positives, -float("inf")).argmax(dim=1)
    negative = dist.masked_fill(~negatives, float("inf")).argmin(dim=1)
    return anchors, positive[anchors], negative[anchors]


def batch_hard_triplet_loss(emb: torch.Tensor, labels: torch.Tensor, margin: float) -> torch.Tensor:
    """Apply triplet loss to the hardest partners of each valid anchor."""
    anchor, positive, negative = hardest_pairs(emb, labels)
    if not len(anchor):
        return emb.sum() * 0

    dist = _unit_distance(emb @ emb.T)
    return F.relu(dist[anchor, positive] - dist[anchor, negative] + margin).mean()


def draw_random_triplets(
    labels: torch.Tensor, generator: torch.Generator
) -> tuple[torch.Tensor, torch.Tensor, torch.Tensor]:
    """Draw one positive and one negative for each anchor that has both."""
    device = labels.device
    labels = labels.to(generator.device)
    same = labels[:, None] == labels[None, :]
    positives = same.clone()
    positives.fill_diagonal_(False)
    negatives = ~same
    anchors = (positives.any(dim=1) & negatives.any(dim=1)).nonzero().flatten()
    if not len(anchors):
        empty = anchors.to(device)
        return empty, empty, empty

    positive = torch.multinomial(positives[anchors].float(), 1, generator=generator).flatten()
    negative = torch.multinomial(negatives[anchors].float(), 1, generator=generator).flatten()
    return anchors.to(device), positive.to(device), negative.to(device)


def random_triplet_loss(
    emb: torch.Tensor, labels: torch.Tensor, margin: float, generator: torch.Generator
) -> torch.Tensor:
    """Apply triplet loss to seeded random partners using unit-vector distance."""
    anchor, positive, negative = draw_random_triplets(labels, generator)
    if not len(anchor):
        return emb.sum() * 0

    anchor_emb = emb[anchor]
    pos_dist = _unit_distance((anchor_emb * emb[positive]).sum(dim=1))
    neg_dist = _unit_distance((anchor_emb * emb[negative]).sum(dim=1))
    return F.relu(pos_dist - neg_dist + margin).mean()
