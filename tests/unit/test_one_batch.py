import torch
from torch import nn

from zen_glasses.models.losses import batch_hard_triplet_loss


def test_model_learns_one_batch_by_heart():
    # A small stand-in keeps this check fast on CPU.
    with torch.random.fork_rng(devices=[]):
        torch.manual_seed(0)
        model = nn.Sequential(nn.Flatten(), nn.Linear(3 * 32 * 32, 16))
        images = torch.randn(16, 3, 32, 32)
        labels = torch.arange(4).repeat_interleave(4)

    def batch_loss():
        embeddings = nn.functional.normalize(model(images), dim=1)
        return batch_hard_triplet_loss(embeddings, labels, margin=0.2)

    optimizer = torch.optim.Adam(model.parameters(), lr=1e-2)
    first = batch_loss().item()
    for _ in range(200):
        optimizer.zero_grad()
        batch_loss().backward()
        optimizer.step()

    assert first > 0
    assert batch_loss().item() < 0.1 * first
