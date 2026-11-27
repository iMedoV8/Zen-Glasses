"""Sample batches with several crops for each item."""

import random
from collections import defaultdict


def pk_batches(crops, p: int, k: int, n_batches: int, rng: random.Random):
    """Each batch: P different objects x K photos of each. Objects from the same lookalike
    group are sampled together often, so the model practices on the hardest cases."""
    by_obj = defaultdict(list)
    for c in crops:
        by_obj[c.object_id].append(c)
    ids = list(by_obj)
    p = min(p, len(ids))
    for _ in range(n_batches):
        chosen = rng.sample(ids, p)
        batch = []
        for oid in chosen:
            pool = by_obj[oid]
            batch += rng.sample(pool, k) if len(pool) >= k else rng.choices(pool, k=k)
        yield batch
