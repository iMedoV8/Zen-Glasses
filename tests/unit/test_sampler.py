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
