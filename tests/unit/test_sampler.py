import random
from collections import Counter
from pathlib import Path

from zen_glasses.common import Crop
from zen_glasses.data.sampler import pk_batches


def test_pk_batches_have_p_objects_with_k_crops_and_repeat_short_pools():
    single = Crop(Path("only.jpg"), "keys", "s1")
    crops = [single] + [
        Crop(Path(f"{object_id}-{i}.jpg"), object_id, "s1")
        for object_id in ("bottle", "charger")
        for i in range(4)
    ]
    rng = random.Random(0)  # noqa: S311 - Reproducible crop sampling.
    batches = list(pk_batches(crops, p=3, k=3, n_batches=4, rng=rng))

    assert len(batches) == 4
    for batch in batches:
        assert Counter(c.object_id for c in batch) == {"keys": 3, "bottle": 3, "charger": 3}
        assert [c for c in batch if c.object_id == "keys"] == [single] * 3


def test_pk_batches_repeat_with_the_same_seed():
    crops = [Crop(Path(f"{i}.jpg"), str(i // 3), "s1") for i in range(12)]
    first_rng = random.Random(0)  # noqa: S311 - Reproducible crop sampling.
    second_rng = random.Random(0)  # noqa: S311 - Independently reproduce the same seed.
    first = list(pk_batches(crops, p=2, k=2, n_batches=4, rng=first_rng))
    second = list(pk_batches(crops, p=2, k=2, n_batches=4, rng=second_rng))

    assert first == second


def _old_batches(crops, p, k, n_batches, rng):
    by_obj = {}
    for crop in crops:
        by_obj.setdefault(crop.object_id, []).append(crop)
    ids = list(by_obj)
    p = min(p, len(ids))
    for _ in range(n_batches):
        chosen = rng.sample(ids, p)
        batch = []
        for oid in chosen:
            pool = by_obj[oid]
            batch += rng.sample(pool, k) if len(pool) >= k else rng.choices(pool, k=k)
        yield batch


def test_train_ladder_keeps_single_session_batches():
    crops = [
        Crop(Path(f"{obj}_{i}.jpg"), obj, "train")
        for obj, count in (("a", 4), ("b", 1), ("c", 4))
        for i in range(count)
    ]
    rng = random.Random(0)  # noqa: S311 - Reproducible sampling.
    old_rng = random.Random(0)  # noqa: S311 - Reproduce the original draws.
    assert list(pk_batches(crops, 2, 3, 20, rng)) == list(_old_batches(crops, 2, 3, 20, old_rng))
    assert rng.getstate() == old_rng.getstate()


def test_train_ladder_picks_different_sessions_where_possible():
    crops = [
        Crop(Path(f"{session}/{obj}/{i}.png"), obj, session)
        for obj, sessions in (("a", ("s1", "s2", "s4")), ("b", ("s1", "s2")))
        for session in sessions
        for i in range(5)
    ]
    rng = random.Random(0)  # noqa: S311 - Reproducible sampling.
    for batch in pk_batches(crops, 2, 3, 20, rng):
        for obj, expected in (("a", 3), ("b", 2)):
            picks = [crop for crop in batch if crop.object_id == obj]
            assert len({crop.path for crop in picks}) == 3
            assert len({crop.session for crop in picks}) == expected
