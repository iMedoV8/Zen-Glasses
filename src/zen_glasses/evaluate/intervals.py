"""Confidence intervals for retrieval scores and live-trial shares."""

from dataclasses import dataclass
from math import sqrt
from statistics import NormalDist

import numpy as np

RESAMPLES = 1000
BOOTSTRAP_SEED = 0
Interval = tuple[float, float]


@dataclass
class BootstrapIntervals:
    products: Interval | None
    pictures: Interval | None


def _bootstrap(totals, counts, n, seed):
    if len(totals) < 2:
        return None
    rng = np.random.default_rng(seed)
    means = np.empty(n)
    for i in range(n):
        draw = rng.integers(len(totals), size=len(totals))
        means[i] = totals[draw].sum() / counts[draw].sum()
    low, high = np.percentile(means, [2.5, 97.5])
    return float(low), float(high)


def bootstrap_intervals(values, labels, *, against=None, n=RESAMPLES, seed=BOOTSTRAP_SEED):
    """Draw products with all their queries, and draw pictures one at a time."""
    values = np.asarray(values, dtype=float)
    if against is not None:
        other = np.asarray(against, dtype=float)
        if other.shape != values.shape:
            raise ValueError("Paired scores must have the same queries.")
        values = values - other  # Subtract first so both models use exactly the same draws.
    _, indexes, counts = np.unique(labels, return_inverse=True, return_counts=True)
    return BootstrapIntervals(
        _bootstrap(np.bincount(indexes, weights=values), counts, n, seed),
        _bootstrap(values, np.ones(len(values)), n, seed),
    )


def wilson_interval(successes: int, trials: int) -> Interval | None:
    """Wilson 95% interval for a share. With no trials there is no interval."""
    if not 0 <= successes <= trials:
        raise ValueError("Expected successes between zero and the number of trials.")
    if not trials:
        return None
    z = NormalDist().inv_cdf(0.975)
    p = successes / trials
    denominator = 1 + z**2 / trials
    centre = (p + z**2 / (2 * trials)) / denominator
    half_width = z * sqrt((p * (1 - p) + z**2 / (4 * trials)) / trials) / denominator
    return max(0.0, centre - half_width), min(1.0, centre + half_width)
