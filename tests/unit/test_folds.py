from pathlib import Path

from zen_glasses.common import Crop


def test_product_folds_are_balanced_disjoint_and_seeded():
    from zen_glasses.data.folds import product_folds

    products = {str(i) for i in range(10)}
    folds = product_folds(products, n=3, seed=0)

    assert [len(fold) for fold in folds] == [4, 3, 3]
    assert set().union(*folds) == products
    assert sum(map(len, folds)) == len(products)
    assert folds == product_folds(products, n=3, seed=0)
    assert folds != product_folds(products, n=3, seed=1)


def test_product_subset_keeps_every_crop_of_each_selected_product():
    from zen_glasses.data.folds import product_subset

    crops = [
        Crop(Path(f"{product}_{i}.jpg"), str(product), "train") for product in range(10) for i in range(2)
    ]
    subset = product_subset(crops, fraction=0.3, seed=0)
    selected = {crop.object_id for crop in subset}

    assert len(selected) == 3
    assert subset == [crop for crop in crops if crop.object_id in selected]
    assert subset == product_subset(crops, fraction=0.3, seed=0)
    assert subset != product_subset(crops, fraction=0.3, seed=1)
