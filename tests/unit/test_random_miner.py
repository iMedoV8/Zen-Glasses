import pytest
import torch

from zen_glasses.models import losses


def _generator():
    return torch.Generator().manual_seed(0)


def test_seeded_triplets_are_repeatable_and_use_the_right_labels():
    labels = torch.tensor([0, 0, 1, 1, 2, 2])
    first = losses.draw_random_triplets(labels, _generator())
    second = losses.draw_random_triplets(labels, _generator())

    for left, right in zip(first, second, strict=True):
        torch.testing.assert_close(left, right)
    anchor, positive, negative = first
    torch.testing.assert_close(anchor, torch.arange(len(labels)))
    assert (positive != anchor).all()
    assert (labels[positive] == labels[anchor]).all()
    assert (labels[negative] != labels[anchor]).all()


def test_random_triplet_loss_is_repeatable():
    labels = torch.tensor([0, 0, 1, 1, 2, 2])
    embeddings = torch.nn.functional.normalize(torch.arange(1, 19).reshape(6, 3).float(), dim=1)

    first = losses.random_triplet_loss(embeddings, labels, 0.2, _generator())
    second = losses.random_triplet_loss(embeddings, labels, 0.2, _generator())

    torch.testing.assert_close(first, second)


def test_identical_positives_and_orthogonal_negatives_have_zero_loss():
    embeddings = torch.eye(3).repeat_interleave(2, dim=0)
    labels = torch.tensor([0, 0, 1, 1, 2, 2])

    assert losses.random_triplet_loss(embeddings, labels, 0.2, _generator()).item() == 0


def test_negatives_equal_to_anchors_have_positive_loss():
    embeddings = torch.tensor([[1.0, 0.0]] * 6)
    labels = torch.tensor([0, 0, 1, 1, 2, 2])

    assert losses.random_triplet_loss(embeddings, labels, 0.2, _generator()).item() > 0


def test_random_triplets_use_euclidean_distance_between_unit_vectors():
    # Both items have identical positives. The distance between the items is 0.1.
    embeddings = torch.tensor([[1.0, 0.0], [0.995, (1 - 0.995**2) ** 0.5]])
    embeddings = embeddings.repeat_interleave(2, dim=0)
    labels = torch.tensor([0, 0, 1, 1])

    loss = losses.random_triplet_loss(embeddings, labels, 0.2, _generator())

    assert loss.item() == pytest.approx(0.1, abs=2e-6)


def test_anchors_without_positives_are_skipped():
    labels = torch.tensor([0, 0, 1])
    anchor, positive, negative = losses.draw_random_triplets(labels, _generator())

    assert anchor.tolist() == [0, 1]
    assert positive.tolist() == [1, 0]
    assert negative.tolist() == [2, 2]

    embeddings = torch.eye(2)[[0, 0, 1]]
    assert losses.random_triplet_loss(embeddings, labels, 0.2, _generator()).item() == 0


def test_a_batch_without_valid_triplets_has_zero_loss_and_gradient():
    embeddings = torch.eye(3, requires_grad=True)
    loss = losses.random_triplet_loss(embeddings, torch.arange(3), 0.2, _generator())

    assert loss.item() == 0
    loss.backward()
    torch.testing.assert_close(embeddings.grad, torch.zeros_like(embeddings))
