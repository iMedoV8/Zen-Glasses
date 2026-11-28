"""Head-camera augmentation (rung 7): make SOP photos look like headset frames.

The changes and ranges are those of docs/training-and-data.md section 2.4: random resized
crop, motion blur, low light, tilt, JPEG compression and sensor noise. Each change has its own
probability in the config. Every random draw uses torch's random numbers, so ``set_seed``
makes the pictures repeatable.
"""

import io

import cv2
import numpy as np
import torch
from PIL import Image
from torchvision.transforms import v2
from torchvision.transforms.v2 import functional as F

from zen_glasses.common import MEAN, STD

DEFAULT_PARAMS = {
    "crop_scale": [0.4, 1.0],
    "crop_ratio": [0.75, 1.33],
    "blur_kernel": [3, 15],
    "blur_p": 0.5,
    "gamma": [1.2, 2.5],
    "brightness_drop": 0.4,
    "low_light_p": 0.5,
    "rotation": 25,
    "rotation_p": 0.5,
    "jpeg_quality": [40, 90],
    "jpeg_p": 0.5,
    "noise_sigma": 0.05,
    "noise_p": 0.5,
}


def _uniform(low: float, high: float) -> float:
    return low + (high - low) * torch.rand(()).item()


def _happens(p: float) -> bool:
    return torch.rand(()).item() < p


class MotionBlur:
    """Smear the picture along a random line, like a moving head."""

    def __init__(self, kernel_range, p: float = 1.0):
        self.low, self.high = kernel_range
        self.p = p
        self.last_kernel = self.last_angle = None

    def __call__(self, image: Image.Image) -> Image.Image:
        if not _happens(self.p):
            return image
        sizes = list(range(self.low | 1, self.high + 1, 2))  # odd sizes only
        size = sizes[int(torch.randint(len(sizes), ()).item())]
        angle = _uniform(0.0, 180.0)
        self.last_kernel, self.last_angle = size, angle
        kernel = np.zeros((size, size), dtype=np.float32)
        kernel[size // 2, :] = 1.0
        turn = cv2.getRotationMatrix2D((size / 2 - 0.5, size / 2 - 0.5), angle, 1.0)
        kernel = cv2.warpAffine(kernel, turn, (size, size))
        kernel /= max(kernel.sum(), 1e-6)
        return Image.fromarray(cv2.filter2D(np.asarray(image), -1, kernel))


class LowLight:
    """Darken the picture: a gamma above 1, then up to `brightness_drop` less brightness."""

    def __init__(self, gamma_range, brightness_drop: float, p: float = 1.0):
        self.gamma_range = gamma_range
        self.brightness_drop = brightness_drop
        self.p = p
        self.last_gamma = self.last_brightness = None

    def __call__(self, image: Image.Image) -> Image.Image:
        if not _happens(self.p):
            return image
        self.last_gamma = _uniform(*self.gamma_range)
        self.last_brightness = _uniform(1.0 - self.brightness_drop, 1.0)
        return F.adjust_brightness(F.adjust_gamma(image, self.last_gamma), self.last_brightness)


class JpegCompression:
    """Save and reload the picture as a JPEG of random quality, like phone streaming."""

    def __init__(self, quality_range, p: float = 1.0):
        self.low, self.high = quality_range
        self.p = p
        self.last_quality = None

    def __call__(self, image: Image.Image) -> Image.Image:
        if not _happens(self.p):
            return image
        self.last_quality = int(torch.randint(self.low, self.high + 1, ()).item())
        buffer = io.BytesIO()
        image.convert("RGB").save(buffer, format="JPEG", quality=self.last_quality)
        buffer.seek(0)
        return Image.open(buffer).convert("RGB")


class Noise:
    """Add phone-sensor noise with a random strength up to `max_sigma` (pictures in 0..1)."""

    def __init__(self, max_sigma: float, p: float = 1.0):
        self.max_sigma = max_sigma
        self.p = p
        self.last_sigma = None

    def __call__(self, picture: torch.Tensor) -> torch.Tensor:
        if not _happens(self.p):
            return picture
        self.last_sigma = _uniform(0.0, self.max_sigma)
        return (picture + torch.randn_like(picture) * self.last_sigma).clamp(0.0, 1.0)


def head_camera_transform(size: int, params: dict) -> v2.Compose:
    """Training transform for rung 7, from a PIL picture to a normalised tensor."""
    unknown = sorted(set(params) - set(DEFAULT_PARAMS))
    if unknown:
        raise ValueError(f"Unknown augment params: {', '.join(unknown)}")
    p = {**DEFAULT_PARAMS, **params}
    return v2.Compose(
        [
            v2.RandomResizedCrop(size, scale=tuple(p["crop_scale"]), ratio=tuple(p["crop_ratio"])),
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
