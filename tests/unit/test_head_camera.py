import numpy as np
import pytest
import torch
from PIL import Image

from zen_glasses.common import train_transform
from zen_glasses.train.augment import (
    DEFAULT_PARAMS,
    JpegCompression,
    LowLight,
    MotionBlur,
    Noise,
    head_camera_transform,
)


def _picture(seed=0, size=48):
    rng = np.random.default_rng(seed)
    return Image.fromarray(rng.integers(0, 256, size=(size, size, 3), dtype=np.uint8))


def test_defaults_match_training_and_data_section_2_4():
    assert DEFAULT_PARAMS["crop_scale"] == [0.4, 1.0]
    assert DEFAULT_PARAMS["crop_ratio"] == [0.75, 1.33]
    assert DEFAULT_PARAMS["blur_kernel"] == [3, 15]
    assert DEFAULT_PARAMS["gamma"] == [1.2, 2.5]
    assert DEFAULT_PARAMS["brightness_drop"] == 0.4
    assert DEFAULT_PARAMS["rotation"] == 25
    assert DEFAULT_PARAMS["jpeg_quality"] == [40, 90]
    assert DEFAULT_PARAMS["noise_sigma"] == 0.05


def test_head_camera_is_seeded_and_sized():
    transform = head_camera_transform(32, DEFAULT_PARAMS)
    torch.manual_seed(7)
    first = transform(_picture())
    torch.manual_seed(7)
    second = transform(_picture())
    assert first.shape == (3, 32, 32)
    assert first.dtype == torch.float32
    torch.testing.assert_close(first, second)


def test_motion_blur_draws_an_odd_kernel_in_range():
    blur = MotionBlur([3, 15])
    for seed in range(20):
        torch.manual_seed(seed)
        out = blur(_picture(seed))
        assert isinstance(out, Image.Image)
        assert 3 <= blur.last_kernel <= 15 and blur.last_kernel % 2 == 1
        assert 0 <= blur.last_angle < 180


def test_low_light_draws_gamma_and_brightness_in_range_and_darkens():
    dark = LowLight([1.2, 2.5], 0.4)
    picture = Image.fromarray(np.full((16, 16, 3), 128, dtype=np.uint8))
    for seed in range(20):
        torch.manual_seed(seed)
        out = dark(picture)
        assert 1.2 <= dark.last_gamma <= 2.5
        assert 0.6 <= dark.last_brightness <= 1.0
        assert np.asarray(out).mean() < 128


def test_noise_draws_sigma_up_to_the_maximum_and_stays_in_range():
    noise = Noise(0.05)
    picture = torch.full((3, 8, 8), 0.5)
    for seed in range(20):
        torch.manual_seed(seed)
        out = noise(picture)
        assert 0 <= noise.last_sigma <= 0.05
        assert out.min() >= 0 and out.max() <= 1


def test_standard_transform_is_unchanged():
    names = [type(step).__name__ for step in train_transform(32, "standard").transforms]
    assert names == ["RandomResizedCrop", "RandomHorizontalFlip", "ColorJitter", "ToTensor", "Normalize"]


def test_train_transform_dispatches_head_camera():
    transform = train_transform(32, "head_camera")
    torch.manual_seed(0)
    assert transform(_picture()).shape == (3, 32, 32)


def test_changed_ranges_are_used():
    params = {**DEFAULT_PARAMS, "blur_kernel": [5, 5], "blur_p": 1.0}
    transform = head_camera_transform(32, params)
    blur = next(step for step in transform.transforms if isinstance(step, MotionBlur))
    torch.manual_seed(0)
    transform(_picture())
    assert blur.last_kernel == 5


def test_unknown_augment_param_is_refused():
    with pytest.raises(ValueError, match="fish"):
        head_camera_transform(32, {**DEFAULT_PARAMS, "fish": 1})


def test_jpeg_compression_draws_quality_in_range():
    jpeg = JpegCompression([40, 90])
    for seed in range(20):
        torch.manual_seed(seed)
        out = jpeg(_picture(seed))
        assert isinstance(out, Image.Image) and out.size == (48, 48)
        assert 40 <= jpeg.last_quality <= 90
