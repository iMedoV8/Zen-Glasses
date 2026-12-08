"""Head-camera augmentation (rung 7): make SOP photos look like headset frames.

The changes and ranges are those of docs/training-and-data.md section 2.4: random resized
crop, motion blur, low light, tilt, JPEG compression and sensor noise. Each change has its own
probability in the config. Every random draw uses torch's random numbers, so ``set_seed``
makes the pictures repeatable.

Decision 24 (training for moved items) adds two steps: a background swap (an SOP photo's white
background replaced by a kept room photo) and a lamp colour cast. They are off unless a config
sets ``background_p`` or ``lamp_p``, so older head-camera configs give exactly the same pictures
and use the same random numbers as before.
"""

import io
import math
from pathlib import Path

import cv2
import numpy as np
import torch
from PIL import Image
from torchvision.transforms import v2
from torchvision.transforms.v2 import functional as F

from zen_glasses.common import IMAGE_EXTS, MEAN, ROOT, STD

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
# Decision 24 steps: off unless the config sets them (rung 7 and 8 configs do).
NEW_STEP_DEFAULTS = {
    "background_p": 0.0,
    "background_border": 0.9,
    "background_white": 240,
    "backgrounds": None,
    "lamp_p": 0.0,
    "lamp_kelvin": [2700, 6500],
}
BACKGROUND_SHORT_SIDE = 320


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


def _resolve(path: str | Path) -> Path:
    path = Path(path)
    return path if path.is_absolute() else ROOT / path


class Backgrounds:
    """The kept room photos (splits/backgrounds_v1/kept.txt), loaded once at a short side of 320 px."""

    def __init__(self, data_dir: str | Path, list: str | Path):  # noqa: A002 - The config key is "list".
        self.root = _resolve(data_dir).resolve()
        source = _resolve(list)
        if not source.is_file():
            raise ValueError(f"backgrounds.list: no kept-photo list at {source}")
        self.paths = []
        for line in source.read_text(encoding="utf-8").splitlines():
            if not (line := line.strip()):
                continue
            relative = Path(line)
            if relative.is_absolute() or ".." in relative.parts or relative.suffix.lower() not in IMAGE_EXTS:
                raise ValueError(f"backgrounds.list: expected a relative picture path, got {line!r}")
            self.paths.append(self.root / relative)
        if not self.paths:
            raise ValueError(f"backgrounds.list: {source} lists no photos")
        self._cache: dict[int, Image.Image] = {}

    def __len__(self) -> int:
        return len(self.paths)

    def get(self, index: int) -> Image.Image:
        if index not in self._cache:
            path = self.paths[index]
            if path.is_symlink() or not path.resolve().is_relative_to(self.root):
                raise ValueError(f"backgrounds.list: {path} is a link or outside {self.root}")
            with Image.open(path) as photo:
                photo = photo.convert("RGB")
                short = min(photo.size)
                if short > BACKGROUND_SHORT_SIDE:
                    scale = BACKGROUND_SHORT_SIDE / short
                    photo = photo.resize((round(photo.width * scale), round(photo.height * scale)))
                self._cache[index] = photo
        return self._cache[index]


def background_mask(picture: np.ndarray, border: float, white: int) -> np.ndarray | None:
    """The near-white area joined to the border, or None when under `border` of the border is white."""
    near = np.all(picture >= white, axis=2)
    ring = np.concatenate([near[0], near[-1], near[1:-1, 0], near[1:-1, -1]])
    if ring.mean() < border:
        return None
    _, labels = cv2.connectedComponents(near.astype(np.uint8), connectivity=4)
    ring_labels = np.concatenate([labels[0], labels[-1], labels[1:-1, 0], labels[1:-1, -1]])
    touching = np.unique(ring_labels[ring])
    return np.isin(labels, touching) & near


class BackgroundSwap:
    """Put an item photographed on white in front of a random kept room photo (Decision 24)."""

    def __init__(self, backgrounds: Backgrounds, p: float = 0.5, border: float = 0.9, white: int = 240):
        self.backgrounds = backgrounds
        self.p, self.border, self.white = p, border, white
        self.last_applied = False
        self.last_background = None

    def __call__(self, image: Image.Image) -> Image.Image:
        self.last_applied = False
        if not _happens(self.p):
            return image
        picture = np.asarray(image.convert("RGB"))
        mask = background_mask(picture, self.border, self.white)
        if mask is None:
            return image
        index = int(torch.randint(len(self.backgrounds), ()).item())
        room = self.backgrounds.get(index)
        width, height = image.size
        ratio = width / height
        if room.width / room.height > ratio:
            crop_w, crop_h = max(1, round(room.height * ratio)), room.height
        else:
            crop_w, crop_h = room.width, max(1, round(room.width / ratio))
        left = int(torch.randint(room.width - crop_w + 1, ()).item())
        top = int(torch.randint(room.height - crop_h + 1, ()).item())
        scene = np.asarray(room.crop((left, top, left + crop_w, top + crop_h)).resize((width, height)))
        self.last_applied, self.last_background = True, self.backgrounds.paths[index]
        return Image.fromarray(np.where(mask[..., None], scene, picture))


def _blackbody_rgb(kelvin: float) -> tuple[float, float, float]:
    """Approximate colour of a lamp at this temperature (Tanner Helland's fit to black-body data,
    https://tannerhelland.com/2012/09/18/convert-temperature-rgb-algorithm-code.html)."""
    t = kelvin / 100
    if t <= 66:
        red = 255.0
        green = 99.4708025861 * math.log(t) - 161.1195681661
    else:
        red = 329.698727446 * (t - 60) ** -0.1332047592
        green = 288.1221695283 * (t - 60) ** -0.0755148492
    if t >= 66:
        blue = 255.0
    elif t <= 19:
        blue = 0.0
    else:
        blue = 138.5177312231 * math.log(t - 10) - 305.0447927307
    return tuple(min(255.0, max(1.0, value)) for value in (red, green, blue))


def lamp_gains(kelvin: float) -> tuple[float, float, float]:
    """Red, green and blue gains for a lamp of this temperature: 6,500 K is neutral, and the
    largest gain is 1, so no channel gets brighter."""
    lamp, neutral = _blackbody_rgb(kelvin), _blackbody_rgb(6500)
    gains = [value / base for value, base in zip(lamp, neutral, strict=True)]
    top = max(gains)
    return tuple(gain / top for gain in gains)


class LampCast:
    """Tint the picture as under a warm or cool indoor lamp (Afifi and Brown 2019)."""

    def __init__(self, kelvin_range, p: float = 0.5):
        self.low, self.high = kelvin_range
        self.p = p
        self.last_kelvin = self.last_gains = None

    def __call__(self, image: Image.Image) -> Image.Image:
        if not _happens(self.p):
            return image
        self.last_kelvin = _uniform(self.low, self.high)
        self.last_gains = lamp_gains(self.last_kelvin)
        picture = np.asarray(image.convert("RGB"), dtype=np.float32) * np.asarray(self.last_gains)
        return Image.fromarray(np.clip(np.rint(picture), 0, 255).astype(np.uint8))


def head_camera_transform(size: int, params: dict) -> v2.Compose:
    """Training transform for rung 7, from a PIL picture to a normalised tensor."""
    unknown = sorted(set(params) - set(DEFAULT_PARAMS) - set(NEW_STEP_DEFAULTS))
    if unknown:
        raise ValueError(f"Unknown augment params: {', '.join(unknown)}")
    p = {**DEFAULT_PARAMS, **NEW_STEP_DEFAULTS, **params}
    first = []
    if p["background_p"] > 0:
        if not p["backgrounds"]:
            raise ValueError("backgrounds.list: background_p needs a backgrounds block with a kept list")
        backgrounds = Backgrounds(**p["backgrounds"])
        first.append(
            BackgroundSwap(backgrounds, p["background_p"], p["background_border"], p["background_white"])
        )
    lamp = [LampCast(p["lamp_kelvin"], p["lamp_p"])] if p["lamp_p"] > 0 else []
    return v2.Compose(
        [
            *first,
            v2.RandomResizedCrop(size, scale=tuple(p["crop_scale"]), ratio=tuple(p["crop_ratio"])),
            v2.RandomHorizontalFlip(),
            MotionBlur(p["blur_kernel"], p["blur_p"]),
            LowLight(p["gamma"], p["brightness_drop"], p["low_light_p"]),
            *lamp,
            v2.RandomApply([v2.RandomRotation(p["rotation"])], p=p["rotation_p"]),
            JpegCompression(p["jpeg_quality"], p["jpeg_p"]),
            v2.PILToTensor(),
            v2.ToDtype(torch.float32, scale=True),
            Noise(p["noise_sigma"], p["noise_p"]),
            v2.Normalize(MEAN, STD),
        ]
    )
