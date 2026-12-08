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


def _kept_room(tmp_path):
    Image.new("RGB", (12, 8), (19, 31, 42)).save(tmp_path / "room.png")
    kept = tmp_path / "kept.txt"
    kept.write_text("room.png\n")
    return {"data_dir": str(tmp_path), "list": str(kept)}


def test_train_ladder_background_swap_preserves_object_and_enclosed_white(tmp_path):
    from zen_glasses.train.augment import Backgrounds, BackgroundSwap

    settings = _kept_room(tmp_path)
    swap = BackgroundSwap(Backgrounds(**settings), p=1, border=0.9, white=240)
    picture = Image.new("RGB", (16, 16), "white")
    picture.paste((22, 33, 44), (3, 3, 13, 13))
    picture.putpixel((7, 7), (255, 255, 255))

    changed = swap(picture)
    assert changed.getpixel((0, 0)) == (19, 31, 42)
    assert changed.getpixel((4, 4)) == (22, 33, 44)
    assert changed.getpixel((7, 7)) == (255, 255, 255)
    assert swap.last_applied and swap.last_background.name == "room.png"

    blocked = Image.new("RGB", (16, 16), "black")
    blocked.paste("white", (2, 2, 14, 14))
    assert swap(blocked) is blocked and not swap.last_applied


@pytest.mark.parametrize("contents", [None, "", "../outside.png\n", "/outside.png\n"])
def test_train_ladder_background_swap_refuses_bad_kept_list(tmp_path, contents):
    kept = tmp_path / "kept.txt"
    if contents is not None:
        kept.write_text(contents)
    with pytest.raises(ValueError, match=r"backgrounds\.list"):
        head_camera_transform(
            16, {"background_p": 1, "backgrounds": {"data_dir": str(tmp_path), "list": str(kept)}}
        )


def test_train_ladder_lamp_gains_and_seeded_augmentation(tmp_path):
    from zen_glasses.train.augment import LampCast, lamp_gains

    warm, neutral = lamp_gains(2700), lamp_gains(6500)
    for gains in (warm, lamp_gains(4000), neutral):
        assert all(0 < gain <= 1 for gain in gains)
        assert max(gains) == 1
    assert warm[0] / warm[2] > neutral[0] / neutral[2]
    lamp = LampCast([2700, 2700], p=1)
    assert lamp(Image.new("RGB", (4, 4), "white")).getpixel((0, 0))[2] < 255
    assert lamp.last_kelvin == 2700 and lamp.last_gains == warm

    transform = head_camera_transform(
        16, {"background_p": 1, "lamp_p": 1, "backgrounds": _kept_room(tmp_path)}
    )
    picture = Image.new("RGB", (16, 16), "white")
    picture.paste("red", (3, 3, 13, 13))
    torch.manual_seed(19)
    first = transform(picture)
    torch.manual_seed(19)
    assert torch.equal(first, transform(picture))


def test_train_ladder_legacy_head_camera_keeps_pixels_and_draws():
    from torchvision.transforms import v2

    from zen_glasses.common import MEAN, STD

    p = DEFAULT_PARAMS
    old = v2.Compose(
        [
            v2.RandomResizedCrop(32, scale=tuple(p["crop_scale"]), ratio=tuple(p["crop_ratio"])),
            v2.RandomHorizontalFlip(),
            MotionBlur(p["blur_kernel"], p["blur_p"]),
            LowLight(p["gamma"], p["brightness_drop"], p["low_light_p"]),
            v2.RandomApply([v2.RandomRotation(p["rotation"])], p=p["rotation_p"]),
            JpegCompression(p["jpeg_quality"], p["jpeg_p"]),
            v2.PILToTensor(),
            v2.ToDtype(torch.float32, scale=True),
            Noise(p["noise_sigma"], p["noise_p"]),
            v2.Normalize(MEAN, STD),
        ]
    )
    picture = _picture()
    torch.manual_seed(929)
    expected = old(picture)
    state = torch.get_rng_state()
    torch.manual_seed(929)
    assert torch.equal(head_camera_transform(32, {})(picture), expected)
    assert torch.equal(torch.get_rng_state(), state)


def test_train_ladder_background_border_counts_each_pixel_once():
    import numpy as np

    from zen_glasses.train.augment import background_mask

    column = np.full((8, 1, 3), 255, dtype=np.uint8)
    column[-1] = 0  # 7 of 8 border pixels are white: 87.5%, under 90%
    assert background_mask(column, 0.9, 240) is None
