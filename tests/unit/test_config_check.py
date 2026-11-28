from pathlib import Path

import pytest
import yaml

from zen_glasses.common import ConfigError, check_config, load_config


@pytest.fixture
def config():
    return {
        "data_dir": "data_fake",
        "run_name": "fake",
        "splits": {"train": ["s1", "s2"], "val": ["s3"], "test": ["s4"]},
        "image_size": 64,
        "objects": [{"id": "bottle", "name": "Bottle", "group": "bottles", "prompt": "water bottle"}],
        "rung": None,
        "backbone": {"name": "stand_in", "pretrained": False},
        "model": {"unfreeze_blocks": 2, "embed_dim": 128},
        "training": {
            "loss": "triplet",
            "margin": 0.2,
            "miner": "batch_hard",
            "batch": {"p": 4, "k": 2},
            "batches_per_epoch": 2,
            "epochs": 2,
            "lr": {"head": 3.0e-4, "backbone": 1.0e-5},
            "weight_decay": 1.0e-4,
            "seed": 42,
        },
    }


def test_check_config_accepts_raw_settings(config):
    check_config(config)


@pytest.mark.parametrize("section", ["", "model", "training"])
def test_check_config_names_unknown_key(config, section):
    settings = config[section] if section else config
    settings["typo"] = 4
    name = f"{section}.typo" if section else "typo"
    with pytest.raises(ConfigError, match=rf"\b{name}\b"):
        check_config(config)


@pytest.mark.parametrize(
    ("keys", "value", "message"),
    [
        (("training", "epochs"), "2", r"training\.epochs"),
        (("training", "batch"), {"p": 1, "k": 2}, r"training\.batch\.p"),
        (("training", "lr", "head"), 0, r"training\.lr\.head"),
        (("backbone", "name"), "unknown", r"backbone\.name"),
        (("backbone", "pretrained"), True, r"backbone\.pretrained"),
        (("backbone", "name"), "resnet18", r"model\.unfreeze_blocks"),
        (("training", "miner"), "random", r"training\.miner.*not built yet.*103"),
        (("training", "loss"), "arcface", r"training\.loss.*not built yet.*107"),
    ],
)
def test_check_config_rejects_unsupported_settings(config, keys, value, message):
    settings = config
    for key in keys[:-1]:
        settings = settings[key]
    settings[keys[-1]] = value
    with pytest.raises(ConfigError, match=message):
        check_config(config)


def test_load_config_checks_before_deriving_fields(config, tmp_path):
    del config["data_dir"]
    path = tmp_path / "missing.yaml"
    path.write_text(yaml.safe_dump(config))
    with pytest.raises(ConfigError, match="data_dir"):
        load_config(path)


def test_load_config_accepts_the_fake_config():
    config = load_config("configs/fake.yaml")
    assert Path(config["data_dir"]).is_absolute()
    assert Path(config["run_dir"]).name == "fake"
    assert set(config["objects_by_id"]) == {item["id"] for item in config["objects"]}
