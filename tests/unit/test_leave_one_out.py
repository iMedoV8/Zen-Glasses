import numpy as np

from zen_glasses.evaluate.metrics import recall_at_k_leave_one_out


def test_leave_one_out_excludes_self_and_drops_queries_without_partners():
    angles = np.deg2rad([0, 30, 5, 12, 140, 180])
    embeddings = np.column_stack((np.cos(angles), np.sin(angles)))

    scores = recall_at_k_leave_one_out(embeddings, ["a", "a", "b", "b", "c", "d"], ks=(1, 5))

    # Only the 12-degree query has a same-product nearest neighbour (5 degrees).
    assert scores["recall_at_1"] == 0.25
    assert scores["recall_at_5"] == 1.0
    assert scores["queries"] == 4
    assert scores["dropped"] == 2
