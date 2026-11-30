"""Load training pictures faster, with exactly the same pictures, order and random edits.

Only choosing the random edits uses random numbers, so that happens in order, in one thread. Opening
pictures and applying the chosen edits use no random numbers, so several threads can do them.
"""

from collections.abc import Callable, Iterable, Iterator
from concurrent.futures import ThreadPoolExecutor

import numpy as np
import torch
from torchvision import transforms
from torchvision.transforms import functional as F

from zen_glasses.common import PICTURE_THREADS

# The standard edits from common.train_transform. Any other edits use the old, one-at-a-time loading.
_STANDARD_STEPS = [
    transforms.RandomResizedCrop,
    transforms.RandomHorizontalFlip,
    transforms.ColorJitter,
    transforms.ToTensor,
    transforms.Normalize,
]


def load_pictures(paths: list, open_picture: Callable, transform: Callable, views: int = 1) -> torch.Tensor:
    """Open and edit the pictures. The result and the random numbers used match the old loading exactly."""
    steps = transform.transforms if type(transform) is transforms.Compose else []
    if [type(step) for step in steps] != _STANDARD_STEPS:
        images = (open_picture(path) for path in paths)
        return torch.stack([transform(image) for image in images for _ in range(views)])

    crop, flip, jitter, _, normalize = steps
    images = list(PICTURE_THREADS.map(open_picture, paths))
    chosen = [(image, _choose_edits(image, crop, flip, jitter)) for image in images for _ in range(views)]
    edited = PICTURE_THREADS.map(lambda item: _apply_edits(*item, crop), chosen)
    return _to_batch(list(edited), normalize)


def _choose_edits(image, crop, flip, jitter):
    """Use the same random numbers, in the same order, as calling the three steps on the picture."""
    box = crop.get_params(image, crop.scale, crop.ratio)
    flipped = bool(torch.rand(1) < flip.p)
    colours = jitter.get_params(jitter.brightness, jitter.contrast, jitter.saturation, jitter.hue)
    return box, flipped, colours


def _apply_edits(image, edits, crop):
    """Do what the three steps do after choosing their edits. This uses no random numbers."""
    box, flipped, (order, *amounts) = edits
    image = F.resized_crop(image, *box, crop.size, crop.interpolation, antialias=crop.antialias)
    if flipped:
        image = F.hflip(image)
    adjust = (F.adjust_brightness, F.adjust_contrast, F.adjust_saturation, F.adjust_hue)
    for index in order.tolist():
        if amounts[index] is not None:
            image = adjust[index](image, amounts[index])
    return np.asarray(image)


def _to_batch(pictures, normalize):
    """Do the same arithmetic as ToTensor and Normalize, but on the whole batch at once."""
    batch = torch.from_numpy(np.stack(pictures)).permute(0, 3, 1, 2).contiguous()
    batch = batch.to(dtype=torch.get_default_dtype()).div(255)
    mean = torch.tensor(normalize.mean).view(-1, 1, 1)
    std = torch.tensor(normalize.std).view(-1, 1, 1)
    return batch.sub_(mean).div_(std)


def load_ahead(batches: Iterable, load: Callable) -> Iterator:
    """Load the next batch while the current one trains.

    Use it inside contextlib.closing. If training stops early, closing waits for the batch that is loading,
    so it cannot use random numbers after the next run sets its seed. Nothing else may use the shared
    random numbers while a batch trains (tests/unit/test_picture_loading.py checks this).
    """
    waiting = iter(batches)
    finished = object()

    def load_next():
        batch = next(waiting, finished)
        return finished if batch is finished else load(batch)

    with ThreadPoolExecutor(1) as loader:
        upcoming = loader.submit(load_next)
        while (loaded := upcoming.result()) is not finished:
            upcoming = loader.submit(load_next)
            yield loaded
