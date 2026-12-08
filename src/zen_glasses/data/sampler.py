"""Sample batches with several crops for each item."""

import random
from collections import defaultdict


def _from_sessions(pool, k: int, rng: random.Random):
    """K pictures of one object from K different sessions where possible (rung 8: the same object
    in two places makes a matching pair). Fills up from the rest when there are fewer sessions."""
    by_session = defaultdict(list)
    for crop in pool:
        by_session[crop.session].append(crop)
    sessions = sorted(by_session)
    chosen_sessions = rng.sample(sessions, min(k, len(sessions)))
    picks = [rng.choice(by_session[session]) for session in chosen_sessions]
    if len(picks) < k:
        rest = [crop for crop in pool if crop not in picks]
        picks += (
            rng.sample(rest, k - len(picks))
            if len(rest) >= k - len(picks)
            else rng.choices(pool, k=k - len(picks))
        )
    return picks


def pk_batches(crops, p: int, k: int, n_batches: int, rng: random.Random):
    """Each batch: P different objects x K photos of each. Objects from the same lookalike
    group are sampled together often, so the model practices on the hardest cases.

    When an object's photos come from several sessions, its K photos come from different
    sessions where possible. With one session (SOP), the draws are exactly as before.
    """
    by_obj = defaultdict(list)
    for c in crops:
        by_obj[c.object_id].append(c)
    ids = list(by_obj)
    several = {oid for oid, pool in by_obj.items() if len({c.session for c in pool}) > 1}
    p = min(p, len(ids))
    for _ in range(n_batches):
        chosen = rng.sample(ids, p)
        batch = []
        for oid in chosen:
            pool = by_obj[oid]
            if oid in several:
                batch += _from_sessions(pool, k, rng)
            else:
                batch += rng.sample(pool, k) if len(pool) >= k else rng.choices(pool, k=k)
        yield batch
