"""Faster picture loading must give training exactly the same numbers (task 123)."""

import copy
import random
import threading
from contextlib import closing
from pathlib import Path

import numpy as np
import pytest
import torch
from PIL import Image

from zen_glasses import common
from zen_glasses.common import ROOT, eval_transform, load_config, load_image, set_seed, train_transform
from zen_glasses.train import runner

RUNG_CONFIGS = [
    path.relative_to(ROOT).as_posix()
    for folder in ("rung5", "rung6")
    for path in sorted((ROOT / "configs" / folder).glob("*.yaml"))
]


@pytest.fixture
def pictures(tmp_path):
    """Pictures of different sizes, shapes, colour modes and file types."""
    rng = np.random.default_rng(0)
    sizes = [(40, 60), (300, 200), (31, 31), (500, 40), (40, 500), (224, 224), (64, 48), (90, 91)]
    paths = []
    for index, (width, height) in enumerate(sizes):
        picture = Image.fromarray(rng.integers(0, 256, (height, width, 3), dtype=np.uint8))
        mode, suffix = [("RGB", "jpg"), ("L", "png"), ("RGBA", "png"), ("P", "png")][index % 4]
        paths.append(tmp_path / f"{index}.{suffix}")
        picture.convert(mode).save(paths[-1])
    return paths


def _old_batch(paths, transform, views):
    images = (load_image(path) for path in paths)
    return torch.stack([transform(image) for image in images for _ in range(views)])


def _random_state():
    return torch.get_rng_state(), random.getstate(), np.random.get_state()[1].tolist()


def _same_state(first, second):
    return torch.equal(first[0], second[0]) and first[1:] == second[1:]


@pytest.mark.parametrize("views", [1, 2])
@pytest.mark.parametrize("size", [32, 224])
def test_repeat_run_records_fast_loading_matches_bit_for_bit(pictures, views, size):
    from zen_glasses.train.loading import load_pictures

    transform = train_transform(size)
    set_seed(3)
    old = [_old_batch(paths, transform, views) for paths in (pictures, pictures[::-1])]
    old_state = _random_state()
    set_seed(3)
    new = [load_pictures(paths, load_image, transform, views) for paths in (pictures, pictures[::-1])]
    for before, after in zip(old, new, strict=True):
        assert before.dtype == after.dtype and before.shape == after.shape
        assert torch.equal(before, after)
        assert after.is_contiguous()
    assert _same_state(old_state, _random_state())


def test_repeat_run_records_standard_edits_use_several_threads(pictures):
    from zen_glasses.train import loading

    together = threading.Barrier(2)

    def open_picture(path):
        if path in pictures[:2]:
            together.wait(timeout=10)  # Passes only when 2 pictures are being opened at once.
        return load_image(path)

    assert len(loading.load_pictures(pictures, open_picture, train_transform(32))) == len(pictures)


@pytest.mark.parametrize("kind", ["head_camera", "wrapped"])
def test_train_ladder_other_edits_keep_the_old_loading(pictures, kind):
    from zen_glasses.train.loading import load_pictures

    main, seen = threading.current_thread(), []
    inner = train_transform(32, "head_camera" if kind == "head_camera" else "standard")

    def transform(image):
        seen.append(threading.current_thread())
        return inner(image)

    set_seed(5)
    old = _old_batch(pictures, inner, 2)
    old_state = _random_state()
    set_seed(5)
    new = load_pictures(pictures, load_image, inner if kind == "head_camera" else transform, 2)
    assert torch.equal(old, new)
    assert _same_state(old_state, _random_state())
    assert all(thread is main for thread in seen)
    assert len(seen) == (0 if kind == "head_camera" else 2 * len(pictures))


def test_repeat_run_records_loads_only_one_batch_ahead_in_order():
    from zen_glasses.train.loading import load_ahead

    loaded, second_ready = [], threading.Event()

    def load(batch):
        loaded.append(batch)
        if batch == 1:
            second_ready.set()
        return batch * 10

    with closing(load_ahead(range(4), load)) as ahead:
        assert next(ahead) == 0
        assert second_ready.wait(timeout=10)  # Batch 1 loads while batch 0 trains.
        assert loaded == [0, 1]
        assert list(ahead) == [10, 20, 30]
    assert loaded == [0, 1, 2, 3]
    assert list(load_ahead([], load)) == []


def test_repeat_run_records_waits_for_the_loading_batch_before_an_error():
    """Otherwise it could use random numbers after the next search trial sets its seed."""
    from zen_glasses.train.loading import load_ahead

    started, finish, finished = threading.Event(), threading.Event(), threading.Event()

    def load(batch):
        if batch == 1:
            started.set()
            assert finish.wait(timeout=10)
            finished.set()
        return batch

    def train():
        with closing(load_ahead(range(3), load)) as ahead:
            for _ in ahead:
                assert started.wait(timeout=10)
                threading.Timer(0.05, finish.set).start()
                raise ValueError("synthetic training problem")

    with pytest.raises(ValueError, match="synthetic training problem"):
        train()
    assert finished.is_set()


def test_repeat_run_records_loading_errors_reach_training():
    from zen_glasses.train.loading import load_ahead

    def load(batch):
        if batch == 1:
            raise OSError("synthetic broken picture")
        return batch

    with closing(load_ahead(range(3), load)) as ahead:
        assert next(ahead) == 0
        with pytest.raises(OSError, match="synthetic broken picture"):
            next(ahead)


@pytest.mark.parametrize("config", RUNG_CONFIGS)
def test_repeat_run_records_a_training_step_uses_no_shared_random_numbers(config):
    """Loading ahead is only safe while this is true."""
    cfg = copy.deepcopy(load_config(config))
    cfg.update(backbone={"name": "stand_in", "pretrained": False}, image_size=32)
    cfg["training"]["batch"] = {"p": 4, "k": 2}
    device = torch.device("cpu")
    set_seed(0)
    model = runner.new_training_model(cfg, device)
    loss, optimizer = runner.make_training_optimizer(cfg, model, device, 4)
    batches = runner.prepare_training_batches(cfg, device, optimizer, loss, 8)
    model.train()
    x = torch.randn(8 * batches.views, 3, 32, 32)
    y = torch.arange(4).repeat_interleave(2 * batches.views)
    before = _random_state()
    for _ in range(2):
        runner.training_step(x, y, model, loss, optimizer, batches)
    assert _same_state(before, _random_state())


def test_train_ladder_training_closes_its_loader_when_a_step_fails(tmp_path, monkeypatch):
    """Training must use load_ahead, and wait for it before passing the error on."""
    from zen_glasses.train import loading

    closed = []

    def watched(batches, load):
        ahead = loading.load_ahead(batches, load)
        try:
            yield from ahead
        finally:
            ahead.close()
            closed.append(True)

    def failing_step(*_args):
        raise RuntimeError("synthetic step failure")

    cfg = load_config("configs/fake_rung4.yaml")
    cfg.update(data_dir=str(tmp_path), image_size=32, eval_protocol="leave_one_out")
    cfg["training"].update(batch={"p": 2, "k": 2}, epochs=1, batches_per_epoch=3)
    crops = {}
    for name, labels in (("train", "abc"), ("val", "de")):
        crops[name] = []
        for label in labels:
            for index in range(2):
                path = tmp_path / f"{label}{index}.png"
                Image.new("RGB", (40, 40), (ord(label), index * 90, 0)).save(path)
                crops[name].append(common.Crop(path, label, name))
    monkeypatch.setenv("ZEN_DEVICE", "cpu")
    monkeypatch.setattr(runner, "load_ahead", watched)
    monkeypatch.setattr(runner, "training_step", failing_step)
    try:
        runner.train(cfg, tmp_path / "run", crops_override=crops)
    except RuntimeError as error:
        assert "synthetic step failure" in str(error)
        assert closed == [True]  # Checked while the error, and so its frames, are still alive.
    else:
        pytest.fail("The step failure did not reach the caller")


def test_train_ladder_validation_fingerprints_match_bit_for_bit(pictures, monkeypatch):
    size, device = 32, torch.device("cpu")
    weights = torch.randn(3 * size * size, 8, generator=torch.Generator().manual_seed(1))

    def embed(x):
        return x.flatten(1) @ weights

    prepare = eval_transform(size)
    expected = []
    for start in range(0, len(pictures), 3):
        x = torch.stack([prepare(load_image(path)) for path in pictures[start : start + 3]])
        expected.append(torch.nn.functional.normalize(embed(x), dim=1).numpy())
    before = _random_state()
    threads, real = set(), common.load_image

    def watched(path):
        threads.add(threading.current_thread())
        return real(path)

    monkeypatch.setattr(common, "load_image", watched)
    found = common.embed_images(embed, pictures, size, device, batch_size=3)
    np.testing.assert_array_equal(found, np.concatenate(expected))
    assert _same_state(before, _random_state())
    assert threading.current_thread() not in threads
    already_open = [load_image(Path(path)) for path in pictures]
    np.testing.assert_array_equal(common.embed_images(embed, already_open, size, device, 3), found)
    assert common.embed_images(embed, [], size, device).shape == (0, 1)
