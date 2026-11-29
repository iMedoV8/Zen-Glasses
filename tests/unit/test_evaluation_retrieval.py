import numpy as np
import pytest

from zen_glasses.evaluate import metrics


def test_train_evaluate_leave_one_out_in_blocks():
    from zen_glasses.evaluate.retrieval import leave_one_out

    angles = np.deg2rad([0, 30, 5, 12, 140, 180])
    vectors = np.column_stack((np.cos(angles), np.sin(angles)))
    labels = ["a", "a", "b", "b", "c", "d"]
    result = leave_one_out(vectors, labels, block_size=1)
    assert result == leave_one_out(vectors, labels, block_size=10)
    assert result.dropped == 2
    assert [q.index for q in result.queries] == [0, 1, 2, 3]
    # Only 12 degrees finds its match first (5 degrees). R=1 for each pair.
    assert [q.average_precision for q in result.queries] == [0, 0, 0, 1]
    original = metrics.recall_at_k_leave_one_out(vectors, labels, (1, 5))
    assert np.mean([q.hit_at_1 for q in result.queries]) == original["recall_at_1"] == 0.25
    assert np.mean([q.hit_at_5 for q in result.queries]) == original["recall_at_5"] == 1


def test_train_evaluate_map_at_r_and_stable_ties():
    from zen_glasses.evaluate.retrieval import leave_one_out

    vectors = np.ones((4, 1))
    result = leave_one_out(vectors, ["a", "b", "a", "a"])
    # Query 0 sees b, a, a in index order, so AP@2 = (0 + 1/2) / 2.
    # Query 2 (and 3) sees a, b, a, so AP@2 = (1 + 0) / 2.
    assert [q.hit_at_1 for q in result.queries] == [False, True, True]
    assert [q.average_precision for q in result.queries] == [0.25, 0.5, 0.5]


def test_train_evaluate_gallery_best_item_missing_item_and_lookalikes():
    from zen_glasses.evaluate.retrieval import gallery

    queries = np.array([[1.0, 0.0]] * 4)
    # Scores for that query: b=.9, a=.8, a=.7, c=1. The overall winner is c,
    # but a comes second among bottles; b wins on bottles. R(a)=2, with no match in top 2.
    memory = np.array([[0.9, 0.0], [0.8, 0.0], [0.7, 0.0], [1.0, 0.0]])
    labels = ["a", "b", "c", "missing"]
    gallery_labels = ["b", "a", "a", "c"]
    groups = {"a": "bottles", "b": "bottles", "c": "keys"}
    result = gallery(queries, labels, memory, gallery_labels, groups=groups, block_size=1)
    assert result == gallery(queries, labels, memory, gallery_labels, groups=groups, block_size=9)
    assert result.dropped == 0
    assert [q.hit_at_1 for q in result.queries] == [False, False, True, False]
    assert [q.hit_at_5 for q in result.queries] == [True, True, True, False]
    assert [q.average_precision for q in result.queries] == [0, 0, 1, 0]
    assert [q.lookalike_hit for q in result.queries] == [False, True, None, None]


@pytest.mark.parametrize("classifier", [False, True])
def test_train_evaluate_gallery_recall_uses_existing_item_ranking(classifier):
    from zen_glasses.evaluate.retrieval import gallery

    labels = ["f", "a"]
    items = list("abcdef")
    # All items tie. Match the existing ranking for the six columns.
    scores = np.ones((2, 6), dtype=np.float32)
    logits = scores if classifier else None
    result = gallery(np.ones((2, 1)), labels, np.ones((6, 1)), items, item_logits=logits)
    for k in (1, 5):
        hits = [getattr(q, f"hit_at_{k}") for q in result.queries]
        assert np.mean(hits) == metrics.recall_at_k(scores, np.array([5, 0]), k)
    assert all(q.lookalike_hit is None for q in result.queries)


def test_train_evaluate_probe_cannot_hit_a_gallery_item_it_cannot_score():
    from zen_glasses.evaluate.retrieval import gallery

    # The probe knows only a. An item with no logit cannot appear in the top five
    # or win by default when the lookalike group has no eligible matches.
    result = gallery(
        np.ones((1, 1)),
        ["b"],
        None,
        ["a", "b"],
        item_logits=np.array([[1.0, -np.inf]]),
        groups={"a": "one", "b": "one"},
    )
    (query,) = result.queries
    assert (query.hit_at_1, query.hit_at_5, query.average_precision, query.lookalike_hit) == (
        False,
        False,
        0.0,
        False,
    )
