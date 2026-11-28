"""Training losses for the item fingerprints."""

from collections.abc import Callable
from dataclasses import dataclass
from math import radians

import torch
import torch.nn.functional as F
from pytorch_metric_learning import losses, miners


@dataclass
class LossBundle:
    """A loss, its trainable parameters, and whether it needs two views."""

    fn: Callable[[torch.Tensor, torch.Tensor, torch.Generator], torch.Tensor]
    params: tuple[torch.nn.Parameter, ...] = ()
    two_views: bool = False


def make_loss(cfg: dict, num_classes: int, embed_dim: int) -> LossBundle:
    """Build the loss selected by the training config."""
    training = cfg["training"]
    name = training["loss"]
    params = training.get("loss_params", {})
    if name == "triplet":
        margin = params["margin"] if "margin" in params else training["margin"]
        if training["miner"] == "random":
            return LossBundle(
                lambda emb, labels, generator: random_triplet_loss(emb, labels, margin, generator)
            )
        return LossBundle(lambda emb, labels, _: batch_hard_triplet_loss(emb, labels, margin))
    if name == "multi_similarity":
        miner = miners.MultiSimilarityMiner(epsilon=params.get("epsilon", 0.1))
        loss = losses.MultiSimilarityLoss(**{key: value for key, value in params.items() if key != "epsilon"})
        return LossBundle(lambda emb, labels, _: loss(emb, labels, miner(emb, labels)))
    if name == "contrastive":
        loss = losses.ContrastiveLoss(**params)
    elif name == "arcface":
        # The config uses degrees, but pytorch-metric-learning takes radians.
        margin = radians(params.get("margin", 28.6))
        loss = losses.ArcFaceLoss(num_classes, embed_dim, margin=margin, scale=params.get("scale", 64))
    elif name == "supcon":
        loss = losses.SupConLoss(**params)
    else:
        raise ValueError(f"Unknown training loss: {name}")
    return LossBundle(lambda emb, labels, _: loss(emb, labels), tuple(loss.parameters()), name == "supcon")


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
