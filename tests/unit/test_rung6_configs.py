"""The ten rung 6 variants are a fair comparison: they differ only in the variant's own keys."""

from pathlib import Path

import pytest
import yaml

from zen_glasses.common import check_config

ROOT = Path(__file__).resolve().parents[2]
VARIANTS = [
    f"{style}{suffix}"
    for style in ("last2", "full", "lora_r4", "lora_r8", "lora_r16")
    for suffix in ("", "_llrd")
]


def _load(name):
    return yaml.safe_load((ROOT / "configs" / "rung6" / f"{name}.yaml").read_text())


def _without_variant_keys(cfg):
    cfg = yaml.safe_load(yaml.safe_dump(cfg))
    cfg.pop("run_name")
    cfg["model"].pop("unfreeze_blocks")
    cfg["model"].pop("lora", None)
    cfg["training"].pop("llrd", None)
    cfg.get("search", {}).get("space", {}).pop("training.llrd", None)
    return cfg


def test_rung6_has_ten_variants():
    stems = [path.stem for path in (ROOT / "configs" / "rung6").glob("*.yaml")]
    assert sorted(stem for stem in stems if not stem.endswith("_tuned")) == sorted(VARIANTS)
    assert sorted(stem for stem in stems if stem.endswith("_tuned")) == sorted(f"{v}_tuned" for v in VARIANTS)


@pytest.mark.parametrize("name", VARIANTS)
def test_rung6_variant_passes_the_config_check(name):
    cfg = _load(name)
    check_config(cfg)
    assert cfg["rung"] == 6
    assert cfg["model"]["unfreeze_blocks"] == {"last2": 2, "full": "all"}.get(name.split("_")[0], 0)
    if name.startswith("lora"):
        rank = int(name.split("_")[1][1:])
        assert cfg["model"]["lora"] == {"rank": rank, "alpha": 2 * rank}
    if name.endswith("_llrd"):
        assert 0.65 <= cfg["training"]["llrd"] <= 0.9
        assert cfg["search"]["space"]["training.llrd"] == {"type": "float", "low": 0.65, "high": 0.9}
    else:
        assert "llrd" not in cfg["training"]


def test_rung6_variants_share_everything_else():
    reference = _without_variant_keys(_load("last2"))
    for name in VARIANTS:
        assert _without_variant_keys(_load(name)) == reference, name


def test_rung6_uses_the_rung5_winner_loss_and_ten_trials():
    """Rung 5's winner (triplet, tuned margin) carries into rung 6, with 10 trials per version.

    Decision 21, changed on 8 December 2026 before any rung 6 score.
    """
    winner = yaml.safe_load((ROOT / "configs" / "rung5" / "triplet_tuned.yaml").read_text())["training"]
    for name in VARIANTS:
        cfg = _load(name)
        for key in ("loss", "margin", "loss_params", "miner"):
            assert cfg["training"].get(key) == winner.get(key), (name, key)
        assert cfg["search"]["trials"] == 10, name


def _leaf(cfg, dotted):
    node = cfg
    for part in dotted.split("."):
        node = node[part]
    return node


def _drop(cfg, dotted):
    parts = dotted.split(".")
    node = cfg
    for part in parts[:-1]:
        node = node[part]
    node.pop(parts[-1])


@pytest.mark.parametrize("name", VARIANTS)
def test_rung6_tuned_config_changes_only_searched_values(name):
    """Each full-run config is its version's config with only the searched values changed (task 131)."""
    base, tuned = _load(name), _load(f"{name}_tuned")
    check_config(tuned)
    assert tuned["run_name"] == f"rung6_{name}_tuned"
    searched = list(base["search"]["space"])
    # Search keys name either a training key ("training.weight_decay") or a learning rate ("lr.backbone").
    paths = [key if not key.startswith("lr.") else f"training.{key}" for key in searched]
    for key, path in zip(searched, paths, strict=True):
        value, rule = _leaf(tuned, path), base["search"]["space"][key]
        if rule["type"] == "choice":
            assert value in rule["values"], (name, key, value)
        else:
            assert isinstance(value, float) and rule["low"] <= value <= rule["high"], (name, key, value)
    rest_base, rest_tuned = yaml.safe_load(yaml.safe_dump(base)), yaml.safe_load(yaml.safe_dump(tuned))
    for cfg in (rest_base, rest_tuned):
        cfg.pop("run_name")
        for path in paths:
            _drop(cfg, path)
    assert rest_tuned == rest_base
