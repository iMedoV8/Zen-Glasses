import json
import socket
from pathlib import Path

import numpy as np
import pytest
import yaml
from PIL import Image

from zen_glasses import common
from zen_glasses.train.runner import train


@pytest.fixture
def frozen_config(tmp_path, monkeypatch):
    monkeypatch.setenv("ZEN_DEVICE", "cpu")

    def reject_connection(*args, **kwargs):
        raise AssertionError("Frozen rung tests must run without the network")

    monkeypatch.setattr(socket.socket, "connect", reject_connection)

    rng = np.random.default_rng(42)

    def make_config(method, layout):
        cfg = {
            "data_dir": str(tmp_path),
            "run_name": "frozen-test",
            "method": method,
            "image_size": 32,
            "backbone": {"name": "stand_in", "pretrained": False},
            "splits": {},
        }
        if method == "linear_probe":
            cfg["probe"] = {"epochs": 3, "lr": 0.01, "weight_decay": 0, "batch_size": 4, "seed": 42}
        if layout == "sessions":
            cfg["objects"] = [{"id": label} for label in ("1", "2")]
        else:
            cfg["label_rule"] = "sop_product"

        for i, name in enumerate(("train", "val", "test")):
            paths = []
            for label in ("1", "2"):
                for n in range(2):
                    path = (
                        tmp_path / "crops" / name / label / f"{n}.jpg"
                        if layout == "sessions"
                        else tmp_path / "products" / f"{i + 1}{label}_{n}.jpg"
                    )
                    path.parent.mkdir(parents=True, exist_ok=True)
                    pixels = rng.integers(0, 256, size=(32, 32, 3), dtype=np.uint8)
                    Image.fromarray(pixels).save(path)
                    paths.append(path.relative_to(tmp_path).as_posix())

            if layout == "sessions":
                cfg["splits"][name] = [name]
            else:
                split = tmp_path / f"{name}.txt"
                split.write_text("\n".join(paths) + "\n")
                cfg["splits"][name] = str(split)

        config_file = tmp_path / "config.yaml"
        config_file.write_text(yaml.safe_dump(cfg))
        return common.load_config(config_file)

    return make_config


def _scores(cfg, run_dir):
    assert train(cfg, run_dir=run_dir) == run_dir
    scores = json.loads((run_dir / "scores.json").read_text())
    assert 0 <= scores["recall_at_1"] <= scores["recall_at_5"] <= 1
    assert scores["queries"] == 4
    assert scores["dropped"] == 0
    assert (run_dir / "metadata.json").is_file()
    return scores


@pytest.mark.parametrize(("layout", "protocol"), [("sessions", "gallery"), ("files", "leave_one_out")])
def test_rung_1_scores_validation(frozen_config, tmp_path, layout, protocol):
    cfg = frozen_config("frozen_knn", layout)
    if layout == "files":
        # SOP retrieval needs the training split list for the run record only.
        (tmp_path / "products" / "11_0.jpg").unlink()

    scores = _scores(cfg, tmp_path / "run")

    assert scores["protocol"] == protocol
    assert -1 <= scores["threshold"] <= 1


def test_rung_1_reuses_fingerprints_until_the_validation_split_changes(frozen_config, tmp_path, monkeypatch):
    cfg = frozen_config("frozen_knn", "files")
    run_dir = tmp_path / "run"
    embed_original = common.embed_images
    calls = []

    def count_embeddings(*args, **kwargs):
        calls.append(True)
        return embed_original(*args, **kwargs)

    monkeypatch.setattr(common, "embed_images", count_embeddings)
    first = _scores(cfg, run_dir)
    assert calls
    calls.clear()
    assert _scores(cfg, run_dir) == first
    assert not calls

    split = Path(cfg["splits"]["val"])
    split.write_text("\n".join(reversed(split.read_text().splitlines())) + "\n")
    _scores(cfg, run_dir)
    assert calls


@pytest.mark.parametrize(("layout", "protocol"), [("sessions", "gallery"), ("files", "leave_one_out")])
def test_rung_2_repeats_validation_scores_with_the_same_seed(frozen_config, tmp_path, layout, protocol):
    cfg = frozen_config("linear_probe", layout)
    first = _scores(cfg, tmp_path / "first")
    second = _scores(cfg, tmp_path / "second")
    assert first["protocol"] == second["protocol"] == protocol
    for key in ("recall_at_1", "recall_at_5"):
        assert second[key] == pytest.approx(first[key], abs=0.005)
    if layout == "files":
        assert first["caveat"] == "probe knows training products only; fingerprints are probe scores"


@pytest.mark.parametrize("method", ["frozen_knn", "linear_probe"])
@pytest.mark.parametrize("layout", ["sessions", "files"])
def test_train_tune_on_validation(frozen_config, tmp_path, monkeypatch, method, layout):
    cfg = frozen_config(method, layout)
    test_pictures = (
        set((tmp_path / "crops" / "test").rglob("*.jpg"))
        if layout == "sessions"
        else {tmp_path / line for line in Path(cfg["splits"]["test"]).read_text().splitlines()}
    )
    open_original = Image.open

    def guard_test_split(path, *args, **kwargs):
        assert Path(path) not in test_pictures, f"Opened a test split picture: {path}"
        return open_original(path, *args, **kwargs)

    monkeypatch.setattr(Image, "open", guard_test_split)
    _scores(cfg, tmp_path / "run")
