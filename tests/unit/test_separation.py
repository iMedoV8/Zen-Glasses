import numpy as np
import pytest

from zen_glasses.train.animation import separation_table


def test_separation_measures_within_and_between_item_similarity():
    labels = np.array(["a", "a", "b", "b", "solo"])
    groups = {"a": "mugs", "b": "mugs", "solo": "keys"}
    mixed = np.array([[1, 0], [0, 1], [1, 0], [0, 1], [1, 0]], dtype=float)  # epoch 0: items mixed
    apart = np.array([[1, 0], [1, 0], [0, 1], [0, 1], [1, 0]], dtype=float)  # epoch 1: items apart
    rows = separation_table({"epoch_000": mixed, "epoch_001": apart}, labels, groups)

    assert [row["group"] for row in rows] == ["mugs", "mugs"]  # one-item groups are skipped
    start, end = rows
    assert start["epoch"] == 0 and end["epoch"] == 1
    # epoch 0: a's two pictures are orthogonal (0), and a vs b pairs average 0.5.
    assert start["within_item"] == pytest.approx(0.0)
    assert start["between_item"] == pytest.approx(0.5)
    assert start["gap"] == pytest.approx(-0.5)
    # epoch 1: same-item pictures identical (1), different items orthogonal (0).
    assert end["within_item"] == pytest.approx(1.0)
    assert end["between_item"] == pytest.approx(0.0)
    assert end["gap"] == pytest.approx(1.0)
