import numpy as np
import pytest

from zen_glasses.evaluate.threshold import pick_threshold


def test_picks_the_best_f1_with_precision_at_least_095():
    scores = np.array([0.9, 0.8, 0.7, 0.6, 0.5])
    correct = np.array([True, True, True, False, True])
    # 0.7 names three right answers (precision 1.0, recall 3/4, F1 0.857); lower thresholds
    # let the wrong 0.6 answer in (precision 0.75); higher ones name fewer right answers.
    threshold, rows = pick_threshold(scores, correct, min_precision=0.95)
    assert threshold == pytest.approx(0.7)
    chosen = [row for row in rows if row["chosen"]]
    assert len(chosen) == 1
    assert chosen[0]["threshold"] == pytest.approx(0.7)
    assert chosen[0]["precision"] == pytest.approx(1.0)
    assert chosen[0]["coverage"] == pytest.approx(3 / 5)
    assert chosen[0]["f1"] == pytest.approx(2 * 0.75 / 1.75)


def test_ties_go_to_the_lower_threshold():
    scores = np.array([0.9, 0.8])
    correct = np.array([True, True])
    # Every threshold up to 0.8 names both right answers (F1 1.0): take the lowest score, 0.8.
    threshold, _ = pick_threshold(scores, correct)
    assert threshold == pytest.approx(0.8)


def test_refuses_when_precision_never_reaches_the_minimum():
    with pytest.raises(ValueError, match="0.95"):
        pick_threshold(np.array([0.9, 0.8]), np.array([False, True]))


def test_table_has_the_grid_and_the_chosen_threshold_in_order():
    scores = np.array([0.9, 0.8, 0.7, 0.6, 0.5])
    correct = np.array([True, True, True, False, True])
    _, rows = pick_threshold(scores, correct)
    thresholds = [row["threshold"] for row in rows]
    assert thresholds == sorted(thresholds)
    for step in range(21):
        assert any(abs(t - step * 0.05) < 1e-9 for t in thresholds)
    zero = next(row for row in rows if row["threshold"] == 0.0)
    assert zero["coverage"] == pytest.approx(1.0)
    assert zero["precision"] == pytest.approx(0.8)
    top = next(row for row in rows if row["threshold"] == pytest.approx(1.0))
    assert top["coverage"] == 0.0 and top["precision"] is None
