from math import sqrt

import pytest
import torch

from zen_glasses.models import losses


def _unit_vectors(degrees):
    angles = torch.deg2rad(torch.tensor(degrees, dtype=torch.float64))
    return torch.stack((angles.cos(), angles.sin()), dim=1)


def test_hardest_pairs_picks_partners_and_skips_the_singleton_anchor():
    embeddings = _unit_vectors([0, 10, 40, 26, 90, 170])
    labels = torch.tensor([0, 0, 0, 1, 1, 2])

    anchors, positives, negatives = losses.hardest_pairs(embeddings, labels)

    assert anchors.tolist() == [0, 1, 2, 3, 4]
    assert positives.tolist() == [2, 2, 0, 4, 3]
    assert negatives.tolist() == [3, 3, 3, 2, 2]


def test_batch_hard_triplet_loss_averages_only_valid_anchors():
    embeddings = _unit_vectors([0, 60, 30])
    labels = torch.tensor([0, 0, 1])

    loss = losses.batch_hard_triplet_loss(embeddings, labels, margin=0.2)

    # Both valid anchors have a positive 60 degrees away and a negative 30 degrees away.
    assert loss.item() == pytest.approx(1 - sqrt(2 - sqrt(3)) + 0.2)


def test_all_same_label_gives_no_pairs_and_zero_loss_and_gradient():
    embeddings = _unit_vectors([0, 10, 40]).requires_grad_()
    labels = torch.zeros(3, dtype=torch.long)

    loss = losses.batch_hard_triplet_loss(embeddings, labels, margin=0.2)

    assert loss.item() == 0
    loss.backward()
    torch.testing.assert_close(embeddings.grad, torch.zeros_like(embeddings))
    for indices in losses.hardest_pairs(embeddings, labels):
        torch.testing.assert_close(indices, torch.empty(0, dtype=torch.long))
