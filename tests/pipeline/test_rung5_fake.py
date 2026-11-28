import csv
import json
import math
import socket
from dataclasses import replace

import numpy as np
import pytest
import torch
import yaml
from PIL import Image

from zen_glasses.common import ROOT, load_config
from zen_glasses.models import losses
from zen_glasses.train import runner


@pytest.mark.parametrize("loss", ["contrastive", "triplet", "multi_similarity", "arcface", "supcon"])
def test_train_ladder_rung5_fake(loss, tmp_path, monkeypatch):
    monkeypatch.setenv("ZEN_DEVICE", "cpu")

    def reject_connection(*args, **kwargs):
        raise AssertionError("Fake rung 5 must run without the network")

    monkeypatch.setattr(socket.socket, "connect", reject_connection)
    raw = yaml.safe_load((ROOT / "configs/fake_rung4.yaml").read_text())
    raw.update(rung=5, data_dir=str(tmp_path), objects=raw["objects"][:3])
    training = raw["training"]
    training.update(loss=loss, loss_params={}, batch={"p": 2, "k": 2}, epochs=1, batches_per_epoch=1)
    if loss != "triplet":
        training["miner"] = "none"
    if loss == "arcface":
        training["lr"]["loss"] = 0.01
    path = tmp_path / "config.yaml"
    path.write_text(yaml.safe_dump(raw))
    cfg = load_config(path)

    rng = np.random.default_rng(0)
    for session in (*cfg["splits"]["train"], *cfg["splits"]["val"]):
        for obj in cfg["objects"]:
            folder = tmp_path / "crops" / session / obj["id"]
            folder.mkdir(parents=True)
            for image in range(2):
                pixels = rng.integers(0, 256, size=(32, 32, 3), dtype=np.uint8)
                Image.fromarray(pixels).save(folder / f"{image}.png")

    optimizers = []
    transformed = []
    scored_batches = []

    def observe_loss(settings, num_classes, embed_dim):
        bundle = losses.make_loss(settings, num_classes, embed_dim)

        def score(emb, labels, generator):
            assert len(emb) == len(labels)
            value = bundle.fn(emb, labels, generator)
            scored_batches.append((labels.tolist(), value.item()))
            return value

        return replace(bundle, fn=score)

    monkeypatch.setattr(runner, "make_loss", observe_loss, raising=False)
    if loss == "arcface":

        class InspectAdamW(torch.optim.AdamW):
            def __init__(self, *args, **kwargs):
                super().__init__(*args, **kwargs)
                start = [p.detach().clone() for p in self.param_groups[-1]["params"]]
                optimizers.append((self, start))

        monkeypatch.setattr(torch.optim, "AdamW", InspectAdamW)
    if loss == "supcon":

        def observe_transform(*args):
            transform = runner_transform(*args)

            def apply(image):
                view = transform(image)
                transformed.append((image, view))
                return view

            return apply

        runner_transform = runner.train_transform
        monkeypatch.setattr(runner, "train_transform", observe_transform)

    run_dir = tmp_path / "run"
    assert runner.train(cfg, run_dir) == run_dir

    with (run_dir / "log.csv").open(newline="") as log:
        before, after = csv.DictReader(log)
    assert (before["epoch"], after["epoch"]) == ("0", "1")
    assert math.isfinite(float(after["loss"]))
    assert 0 <= float(after["val_recall_at_1"]) <= 1
    assert (run_dir / "curves.png").is_file()
    assert (run_dir / "snapshots.npz").is_file()
    record = json.loads((run_dir / "metadata.json").read_text())
    assert record["config"]["training"]["loss"] == loss
    checkpoint = torch.load(run_dir / "best.pt", weights_only=True, map_location="cpu")
    assert checkpoint["epoch"] == 1

    if loss == "arcface":
        ((optimizer, start),) = optimizers
        assert len(optimizer.param_groups) == 3
        group = optimizer.param_groups[2]
        assert group["initial_lr"] == group["lr"] == 0.01
        assert group["lr"] / optimizer.param_groups[0]["lr"] == pytest.approx(10)
        (centres,) = group["params"]
        assert centres.shape == (3, 16)
        assert not torch.equal(centres, start[0])
    ((labels, value),) = scored_batches
    assert float(after["loss"]) == round(value, 4)
    if loss == "supcon":
        assert after["views_per_batch"] == "8"
        assert len(transformed) == len(labels) == 8
        for index in range(0, 8, 2):
            image, first = transformed[index]
            second_image, second = transformed[index + 1]
            assert image is second_image
            assert not torch.equal(first, second)
            assert labels[index] == labels[index + 1]
    else:
        assert len(labels) == 4
