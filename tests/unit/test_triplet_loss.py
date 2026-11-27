import torch

from zen_glasses.models.losses import batch_hard_triplet_loss


def test_triplet_loss_is_zero_for_identical_positives_and_orthogonal_negatives():
    embeddings = torch.tensor([[1.0, 0.0], [1.0, 0.0], [0.0, 1.0], [0.0, 1.0]])
    labels = torch.tensor([0, 0, 1, 1])

    assert batch_hard_triplet_loss(embeddings, labels, margin=0.2).item() == 0.0


def test_closer_lookalikes_produce_loss_and_gradient():
    embeddings = torch.tensor([[1.0, 0.0], [0.0, 1.0], [0.8, 0.6], [0.8, 0.6]], requires_grad=True)
    labels = torch.tensor([0, 0, 1, 1])

    loss = batch_hard_triplet_loss(embeddings, labels, margin=0.2)
    assert loss.item() > 0.0
    loss.backward()
    assert embeddings.grad is not None
    assert torch.isfinite(embeddings.grad).all()
    assert embeddings.grad.abs().sum() > 0
