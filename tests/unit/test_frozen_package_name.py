import pytest

from zen_glasses.export.package import frozen_package_name


@pytest.mark.parametrize(
    ("kind", "name"),
    [
        ("dinov3_small", "dinov3-frozen"),
        ("vit_small_patch16_dinov3.lvd1689m", "dinov3-frozen"),
        ("dinov2_small", "dinov2-frozen"),
        ("vit_small_patch14_dinov2.lvd142m", "dinov2-frozen"),
        ("stand_in", "stand_in-frozen"),
    ],
)
def test_frozen_package_is_named_after_its_backbone(kind, name):
    assert frozen_package_name(kind) == name
