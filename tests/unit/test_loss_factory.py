from math import radians

import pytest
import torch
from pytorch_metric_learning import losses as metric_losses
from pytorch_metric_learning import miners
from torch import nn
from torch.nn.functional import normalize

from zen_glasses.models import losses


def _make_loss(name, num_classes=3, embed_dim=8, miner="none", **params):
    cfg = {"training": {"loss": name, "miner": miner, "margin": 0.2, "loss_params": params}}
    return losses.make_loss(cfg, num_classes, embed_dim)


@pytest.mark.parametrize("name", ["contrastive", "triplet", "multi_similarity", "arcface", "supcon"])
def test_train_ladder_loss_learns_one_batch(name):
    with torch.random.fork_rng(devices=[]):
        torch.manual_seed(0)
        model = nn.Linear(12, 8)
        inputs = torch.randn(12, 12)
        labels = torch.arange(3).repeat_interleave(4)
        bundle = _make_loss(name, miner="batch_hard" if name == "triplet" else "none")

    assert bundle.two_views is (name == "supcon")
    assert bool(bundle.params) is (name == "arcface")
    optimizer = torch.optim.Adam([*model.parameters(), *bundle.params], lr=0.03)
    generator = torch.Generator().manual_seed(0)

    def batch_loss():
        return bundle.fn(normalize(model(inputs), dim=1), labels, generator)

    loss = batch_loss()
    assert loss.ndim == 0 and torch.isfinite(loss)
    first = loss.item()
    assert first > 0
    for step in range(100):
        optimizer.zero_grad()
        loss.backward()
        if step == 0:
            for parameter in [*model.parameters(), *bundle.params]:
                assert parameter.grad is not None
                assert torch.isfinite(parameter.grad).all()
                assert parameter.grad.abs().sum() > 0
        optimizer.step()
        loss = batch_loss()

    assert loss.item() <= 0.5 * first


@pytest.mark.parametrize("miner", ["random", "batch_hard"])
@pytest.mark.parametrize("params", [{}, {"margin": 0.4}])
def test_triplet_factory_uses_our_miner_and_margin(miner, params):
    embeddings = normalize(torch.arange(1, 25).reshape(6, 4).float(), dim=1)
    labels = torch.tensor([0, 1, 2, 0, 1, 2])
    generator = torch.Generator().manual_seed(0)
    bundle = _make_loss("triplet", miner=miner, **params)

    actual = bundle.fn(embeddings, labels, generator)
    margin = params.get("margin", 0.2)
    if miner == "random":
        expected = losses.random_triplet_loss(embeddings, labels, margin, generator.manual_seed(0))
    else:
        expected = losses.batch_hard_triplet_loss(embeddings, labels, margin)
    torch.testing.assert_close(actual, expected)


@pytest.mark.parametrize(
    ("name", "metric_loss", "params"),
    [
        ("contrastive", metric_losses.ContrastiveLoss, {"pos_margin": 0.1, "neg_margin": 1.2}),
        ("supcon", metric_losses.SupConLoss, {"temperature": 0.2}),
    ],
)
def test_unmined_losses_use_the_config_settings(name, metric_loss, params):
    embeddings = normalize(torch.arange(1, 25).reshape(6, 4).float(), dim=1)
    labels = torch.arange(3).repeat_interleave(2)
    bundle = _make_loss(name, **params)

    expected = metric_loss(**params)(embeddings, labels)
    torch.testing.assert_close(bundle.fn(embeddings, labels, torch.Generator()), expected)


def test_multi_similarity_uses_mined_pairs():
    angles = torch.deg2rad(torch.tensor([0, 10, 15, 40, 110, 130], dtype=torch.float64))
    embeddings = torch.stack((angles.cos(), angles.sin()), dim=1)
    labels = torch.arange(3).repeat_interleave(2)
    bundle = _make_loss("multi_similarity", alpha=3, beta=40, base=0.6, epsilon=0.2)
    metric = metric_losses.MultiSimilarityLoss(alpha=3, beta=40, base=0.6)
    pairs = miners.MultiSimilarityMiner(epsilon=0.2)(embeddings, labels)
    expected = metric(embeddings, labels, pairs)

    assert not torch.isclose(expected, metric(embeddings, labels))
    torch.testing.assert_close(bundle.fn(embeddings, labels, torch.Generator()), expected)


def test_arcface_converts_config_margin_from_degrees_to_radians():
    bundle = _make_loss("arcface", num_classes=2, embed_dim=3, margin=28.6, scale=32)
    (centres,) = bundle.params
    reference = metric_losses.ArcFaceLoss(2, 3, margin=radians(28.6), scale=32)
    with torch.no_grad():
        centres.copy_(torch.tensor([[0.8, 0.6, 0.0], [0.0, 0.6, 0.8]]))
        reference.weight.copy_(centres)
    embeddings = torch.eye(3)[[0, 2]]
    labels = torch.tensor([0, 1])

    actual = bundle.fn(embeddings, labels, torch.Generator())
    torch.testing.assert_close(actual, reference(embeddings, labels))
