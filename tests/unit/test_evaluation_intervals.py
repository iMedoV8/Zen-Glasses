import numpy as np
import pytest


def test_train_evaluate_product_and_picture_intervals_use_query_weighted_means():
    from zen_glasses.evaluate.intervals import bootstrap_intervals

    # Product draws aa, ab/ba, bb yield 0, 1/4, 1. The picture draw's chance
    # of 4 hits is 1/256 and of 3 is 12/256, so its upper endpoint is 3/4.
    values = [0, 0, 0, 1]
    labels = ["a", "a", "a", "b"]
    result = bootstrap_intervals(values, labels, n=10000)
    assert result.products == (0, 1)
    assert result.pictures == (0, 0.75)
    assert result == bootstrap_intervals(values, labels, n=10000)


def test_train_evaluate_paired_interval_uses_the_same_draw():
    from zen_glasses.evaluate.intervals import bootstrap_intervals

    # Both models find identical items, so every paired difference is zero.
    values = np.array([0, 0, 1, 1])
    result = bootstrap_intervals(values, ["a", "a", "b", "b"], against=values)
    assert result.products == result.pictures == (0, 0)


@pytest.mark.parametrize(
    "values,labels,pictures", [([], [], None), ([1], ["a"], None), ([0, 1], ["a", "a"], (0, 1))]
)
def test_train_evaluate_interval_requires_two_units(values, labels, pictures):
    from zen_glasses.evaluate.intervals import bootstrap_intervals

    result = bootstrap_intervals(values, labels)
    assert result.products is None
    assert result.pictures == pictures


def test_train_evaluate_wilson_interval_for_trials():
    from zen_glasses.evaluate.intervals import wilson_interval

    # For 38/40: denominator 1.09604, centre 0.91057, half-width 0.07560.
    assert wilson_interval(38, 40) == pytest.approx((0.83496, 0.98618), abs=0.00002)
