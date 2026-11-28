import torch
from pytorch_metric_learning import distances, losses, miners, reducers

from zen_glasses.models.losses import batch_hard_triplet_loss


def test_batch_hard_triplet_matches_library_with_a_plain_mean():
    angles = torch.deg2rad(torch.tensor([0, 10, 25, 70, 100, 107], dtype=torch.float64))
    embeddings = torch.stack((angles.cos(), angles.sin()), dim=1)
    labels = torch.arange(3).repeat_interleave(2)
    distance = distances.LpDistance(normalize_embeddings=True)
    triplets = miners.BatchHardMiner(distance=distance)(embeddings, labels)
    margin = 0.2
    library = losses.TripletMarginLoss(margin=margin, distance=distance, reducer=reducers.MeanReducer())

    # Each anchor has a positive and a negative, and some hinges are zero.
    torch.testing.assert_close(triplets[0], torch.arange(len(labels)))
    expected = library(embeddings, labels, triplets)
    nonzero_mean = losses.TripletMarginLoss(margin=margin, distance=distance)(embeddings, labels, triplets)
    assert 0 < expected < nonzero_mean
    torch.testing.assert_close(
        batch_hard_triplet_loss(embeddings, labels, margin), expected, atol=1e-5, rtol=0
    )
