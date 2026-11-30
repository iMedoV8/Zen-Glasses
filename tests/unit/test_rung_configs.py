from pathlib import Path

import pytest
import yaml

from zen_glasses.common import load_config

CONFIGS = Path(__file__).resolve().parents[2] / "configs"


@pytest.mark.parametrize("prefix", ["", "fake_"], ids=["sop", "fake"])
def test_rung4_differs_from_rung3_only_in_miner(prefix):
    rung3 = yaml.safe_load((CONFIGS / f"{prefix}rung3.yaml").read_text())
    rung4 = yaml.safe_load((CONFIGS / f"{prefix}rung4.yaml").read_text())

    assert rung3.pop("rung") == 3
    assert rung4.pop("rung") == 4
    assert rung3.pop("run_name") == f"{prefix}rung3"
    assert rung4.pop("run_name") == f"{prefix}rung4"
    assert rung3["training"].pop("miner") == "random"
    assert rung4["training"].pop("miner") == "batch_hard"
    assert rung4 == rung3


def test_repeat_run_records_rung4_tuned_config_is_exactly_trial_11():
    default = yaml.safe_load((CONFIGS / "rung4.yaml").read_text())
    tuned = yaml.safe_load((CONFIGS / "rung4_tuned.yaml").read_text())

    assert tuned.pop("run_name") == "rung4_tuned"
    assert tuned["training"]["lr"].pop("backbone") == 8.136691985241503e-05
    assert tuned["training"].pop("weight_decay") == 0.07921365240365517
    default.pop("run_name")
    default["training"]["lr"].pop("backbone")
    default["training"].pop("weight_decay")
    assert tuned == default
    assert Path(load_config("configs/rung4_tuned.yaml")["run_dir"]).name == "rung4_tuned"
