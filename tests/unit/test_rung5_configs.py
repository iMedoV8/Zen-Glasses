import pytest
import yaml

from zen_glasses.common import ROOT, check_config
from zen_glasses.train.search import apply_overrides

CONFIGS = ROOT / "configs"
LOSS_RANGES = {
    "contrastive": {"pos_margin": (0, 0.5), "neg_margin": (0.3, 1.5)},
    "triplet": {"margin": (0.05, 0.5)},
    "multi_similarity": {"alpha": (1, 5), "beta": (20, 60), "base": (0.3, 0.7)},
    "arcface": {"margin": (10, 40), "scale": (16, 64)},
    "supcon": {"temperature": (0.03, 0.3)},
}


@pytest.mark.parametrize("loss", LOSS_RANGES)
def test_train_ladder_rung5_presets_keep_rung4_setup_and_search_budget(loss):
    cfg = yaml.safe_load((CONFIGS / "rung5" / f"{loss}.yaml").read_text())
    baseline = yaml.safe_load((CONFIGS / "rung4.yaml").read_text())
    check_config(cfg)
    space = cfg["search"]["space"]
    ranges = LOSS_RANGES[loss]
    for setting, (low, high) in ranges.items():
        key = f"loss_params.{setting}"
        assert space[key] == {"type": "float", "low": low, "high": high}
        for value in (low, high):
            updated = apply_overrides(cfg, {key: value})
            assert updated["training"]["loss_params"][setting] == value
        del space[key]

    assert cfg.pop("rung") == 5
    assert cfg.pop("run_name") == f"rung5_{loss}"
    baseline.pop("rung")
    baseline.pop("run_name")
    training = cfg["training"]
    assert training.pop("loss") == loss
    assert training.pop("miner") == ("batch_hard" if loss == "triplet" else "none")
    params = training.pop("loss_params")
    assert set(params) == set(ranges) | ({"epsilon"} if loss == "multi_similarity" else set())
    if loss == "arcface":
        assert training["lr"].pop("loss") == 0.01
    del baseline["training"]["loss"], baseline["training"]["miner"]

    assert cfg["search"] == baseline["search"]
    assert cfg == baseline
