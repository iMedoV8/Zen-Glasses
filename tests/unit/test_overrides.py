from copy import deepcopy

import pytest
import yaml

from zen_glasses.common import ROOT, ConfigError


def test_apply_overrides_resolves_dotted_keys_without_mutating_config():
    from zen_glasses.train.search import apply_overrides

    cfg = yaml.safe_load((ROOT / "configs/rung4.yaml").read_text())
    original = deepcopy(cfg)
    updated = apply_overrides(
        cfg, {"lr.backbone": 3e-5, "training.batch.p": 64, "training.weight_decay": 0.1}
    )

    assert cfg == original
    assert updated["training"]["lr"]["backbone"] == 3e-5
    assert updated["training"]["batch"]["p"] == 64
    assert updated["training"]["weight_decay"] == 0.1
    updated["training"]["batch"]["k"] = 1
    assert cfg == original


def test_apply_overrides_refuses_an_unknown_key():
    from zen_glasses.train.search import apply_overrides

    cfg = yaml.safe_load((ROOT / "configs/rung4.yaml").read_text())

    with pytest.raises(ConfigError, match=r"lr\.missing"):
        apply_overrides(cfg, {"lr.missing": 3e-5})
