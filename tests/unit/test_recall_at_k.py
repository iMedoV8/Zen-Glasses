import numpy as np

from zen_glasses.evaluate.metrics import recall_at_k


def test_recall_matches_four_hand_ranked_queries():
    scores = np.array(
        [
            [6, 5, 4, 3, 2, 1],  # correct object ranks first
            [6, 5, 4, 3, 2, 1],  # third
            [6, 5, 4, 3, 2, 1],  # sixth
            [6, 5, 4, 3, 2, 1],  # first
        ]
    )
    true_idx = np.array([0, 2, 5, 0])

    assert recall_at_k(scores, true_idx, 1) == 0.5
    assert recall_at_k(scores, true_idx, 5) == 0.75
