"""Choose training subsets and folds by product, keeping each product whole."""

from collections.abc import Iterable
from math import ceil

import numpy as np

from zen_glasses.common import Crop


def product_subset(crops: list[Crop], fraction: float, seed: int) -> list[Crop]:
    """Keep every crop of a seeded fraction of the distinct products."""
    products = sorted({crop.object_id for crop in crops})
    shuffled = np.random.default_rng(seed).permutation(products)
    selected = set(shuffled[: ceil(fraction * len(products))])
    return [crop for crop in crops if crop.object_id in selected]


def product_folds(product_ids: Iterable[str], n: int, seed: int) -> list[set[str]]:
    """Shuffle the products once, then split them into n balanced groups."""
    products = np.random.default_rng(seed).permutation(sorted(set(product_ids)))
    return [set(group.tolist()) for group in np.array_split(products, n)]
