import csv
import json
import socket

import numpy as np
import yaml
from PIL import Image

from zen_glasses.common import ROOT, load_config
from zen_glasses.train.runner import train


def test_rung3_logs_a_lower_learning_rate_after_warmup(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("ZEN_DEVICE", "cpu")

    def reject_connection(*args, **kwargs):
        raise AssertionError("Fake rung 3 must run without the network")

    monkeypatch.setattr(socket.socket, "connect", reject_connection)
    raw = yaml.safe_load((ROOT / "configs/fake_rung3.yaml").read_text())
    raw["data_dir"] = str(tmp_path)
    raw["objects"] = raw["objects"][:2]
    raw["training"]["batch"] = {"p": 2, "k": 2}
    path = tmp_path / "fake_rung3.yaml"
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

    run_dir = train(cfg, tmp_path / "run")

    with (run_dir / "log.csv").open(newline="") as log:
        rows = list(csv.DictReader(log))
    assert [int(row["epoch"]) for row in rows] == [0, 1, 2, 3]
    assert [float(row["lr_head"]) for row in rows] == [1e-4, 1e-3, 5e-4, 0.0]
    settings = json.loads((run_dir / "metadata.json").read_text())["config"]["training"]
    assert settings["schedule"] == {"kind": "cosine", "warmup_epochs": 1}
    assert settings["mixed_precision"] == "bf16"
    assert capsys.readouterr().out.count("bf16 was skipped") == 1
