import json
import socket
from pathlib import Path

import numpy as np
import pytest
import yaml
from PIL import Image

from zen_glasses import common
from zen_glasses.common import ROOT, ConfigError, load_config
from zen_glasses.train import runner
from zen_glasses.train.search import run_mode


@pytest.fixture
def loso_config(tmp_path, monkeypatch):
    monkeypatch.setenv("ZEN_DEVICE", "cpu")

    def reject_connection(*args, **kwargs):
        raise AssertionError("LOSO must run without the network")

    monkeypatch.setattr(socket.socket, "connect", reject_connection)
    rng = np.random.default_rng(0)
    for session in ("s1", "s2", "s3", "s4"):
        for obj in ("mug_a", "mug_b"):
            folder = tmp_path / "ours" / "crops" / session / obj
            folder.mkdir(parents=True)
            for image in range(2):
                pixels = rng.integers(0, 256, size=(32, 32, 3), dtype=np.uint8)
                Image.fromarray(pixels).save(folder / f"{image}.png")

    raw = yaml.safe_load((ROOT / "configs/fake_rung8.yaml").read_text())
    raw.pop("init_from", None)
    raw.pop("extra_val", None)
    raw["data_dir"] = str(tmp_path / "ours")
    raw["run_name"] = f"loso_{tmp_path.name}"
    raw["image_size"] = 32
    raw["training"].update(batch={"p": 2, "k": 2}, epochs=1, batches_per_epoch=1, patience=None)
    raw["search"]["loso_sessions"] = ["s1", "s2", "s3"]
    path = tmp_path / "loso.yaml"
    path.write_text(yaml.safe_dump(raw))
    cfg = load_config(path)
    cfg["run_dir"] = str(tmp_path / "runs" / raw["run_name"])
    return cfg


def test_loso_trains_three_folds_and_never_opens_s4(loso_config, monkeypatch):
    real_load = common.load_image

    def guarded_load(path):
        if "/s4/" in Path(path).as_posix():
            raise AssertionError(f"The test session was opened: {path}")
        return real_load(path)

    monkeypatch.setattr(common, "load_image", guarded_load)
    monkeypatch.setattr(runner, "load_image", guarded_load)
    out = run_mode(loso_config, "loso")

    record = json.loads((out / "loso.json").read_text())
    assert [fold["held_out"] for fold in record["folds"]] == ["s1", "s2", "s3"]
    assert all(0 <= fold["recall_at_1"] <= 1 for fold in record["folds"])
    assert record["mean"] == pytest.approx(np.mean([fold["recall_at_1"] for fold in record["folds"]]))
    assert "std" in record


def test_loso_refuses_the_test_session(loso_config):
    loso_config["search"]["loso_sessions"] = ["s1", "s2", "s4"]
    with pytest.raises(ConfigError, match="test"):
        run_mode(loso_config, "loso")
