from pathlib import Path

import pytest
import yaml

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
