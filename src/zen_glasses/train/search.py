"""Tune training settings and cross-check them on folds and seeds."""

import argparse
import csv
import json
from copy import deepcopy
from pathlib import Path
from statistics import mean, stdev

import optuna
import yaml

from zen_glasses.common import ROOT, ConfigError, check_config, list_crops, list_split, load_config
from zen_glasses.data.folds import product_folds, product_subset
from zen_glasses.train.runner import train


def _config_settings(cfg):
    return {key: value for key, value in cfg.items() if key not in ("run_dir", "objects_by_id")}


def _override_slot(cfg, name):
    *parents, leaf = name.split(".")
    for base in (cfg, cfg.get("training", {})):
        node = base
        for key in parents:
            node = node.get(key) if isinstance(node, dict) else None
        if isinstance(node, dict) and leaf in node:
            return node, leaf
    raise ConfigError(f"search.space.{name}: unknown config key")


def apply_overrides(cfg: dict, settings: dict) -> dict:
    """Copy the config, apply dotted settings, and check the result."""
    updated = deepcopy(cfg)
    for name, value in settings.items():
        node, key = _override_slot(updated, name)
        node[key] = deepcopy(value)
    check_config(_config_settings(updated))
    return updated


def _same_split(left, right):
    if isinstance(left, str) and isinstance(right, str):
        return (ROOT / left).resolve() == (ROOT / right).resolve()
    if isinstance(left, list) and isinstance(right, list):
        return left == right or not set(left).isdisjoint(right)
    return False


def _check_validation(cfg):
    splits = cfg["splits"]
    for name in ("val", "train"):
        if _same_split(splits[name], splits.get("test")):
            raise ConfigError(f"train-tune-on-validation: splits.{name} overlaps splits.test")


def _suggest(trial, name, entry):
    kind = entry["type"]
    if kind == "choice":
        return trial.suggest_categorical(name, entry["values"])
    low, high = entry["low"], entry["high"]
    if kind == "int":
        return trial.suggest_int(name, low, high)
    return trial.suggest_float(name, low, high, log=kind == "log_float")


def _trial_row(trial):
    scores = trial.intermediate_values
    return {
        "number": trial.number,
        "settings": trial.params,
        "state": trial.state.name,
        "recall_at_1": max(scores.values(), default=None),
        "epochs_run": len(scores),
    }


def _write_trials(out, study):
    path = out / "trials.csv"
    staging = path.with_suffix(".tmp")
    rows = [_trial_row(trial) for trial in study.trials]
    with staging.open("w", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(file, fieldnames=["number", "settings", "state", "recall_at_1", "epochs_run"])
        writer.writeheader()
        for row in rows:
            writer.writerow({**row, "settings": json.dumps(row["settings"], sort_keys=True)})
    staging.replace(path)


def _write_json(path, data):
    path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")


def _search(cfg, out):
    search = cfg["search"]
    seed = search["seed"]
    for name in search["space"]:
        _override_slot(cfg, name)
    crops = {
        "train": product_subset(list_split(cfg, "train"), search.get("subset", 0.3), seed),
        "val": list_split(cfg, "val"),
    }
    if "gallery" in cfg["splits"]:
        crops["gallery"] = list_split(cfg, "gallery")
    out.mkdir(parents=True, exist_ok=True)
    study = optuna.create_study(
        direction="maximize",
        sampler=optuna.samplers.TPESampler(seed=seed),
        pruner=optuna.pruners.MedianPruner(n_warmup_steps=1),
    )

    def objective(trial):
        settings = {name: _suggest(trial, name, entry) for name, entry in search["space"].items()}
        trial_cfg = apply_overrides(cfg, settings)
        _check_validation(trial_cfg)
        trial_cfg["training"].update(epochs=search["epochs"], patience=None, seed=seed)
        scores = []

        def report(epoch, score):
            scores.append(score)
            trial.report(score, epoch - 1)
            if trial.should_prune():
                raise optuna.TrialPruned()
            return False

        train(trial_cfg, out / f"trial_{trial.number}", on_epoch=report, crops_override=crops)
        return max(scores)

    try:
        study.optimize(
            objective,
            n_trials=search["trials"],
            callbacks=[lambda study, _: _write_trials(out, study)],
            catch=(ValueError, RuntimeError, OSError),
        )
    except BaseException:
        _write_trials(out, study)
        raise
    try:
        best = study.best_trial
    except ValueError:
        raise ConfigError(f"No trial completed. See {out / 'trials.csv'}.") from None

    best_cfg = _config_settings(apply_overrides(cfg, best.params))
    _write_json(out / "best.json", _trial_row(best))
    (out / "best_config.yaml").write_text(yaml.safe_dump(best_cfg, sort_keys=False), encoding="utf-8")


def _fold_crops(crops, seed):
    folds = product_folds({crop.object_id for crop in crops}, n=3, seed=seed)
    if not all(folds):
        raise ConfigError("Folds need at least three training products")
    for held_out in folds:
        yield {
            "train": [crop for crop in crops if crop.object_id not in held_out],
            "val": [crop for crop in crops if crop.object_id in held_out],
        }


def _train_and_score(cfg, folder, crops=None):
    """Train without opening the test split. Without crops, use and record the config's own splits."""
    scores = []

    def record_score(_epoch, score):
        scores.append(score)
        return False

    run_dir = train(cfg, folder, on_epoch=record_score, crops_override=crops, record_test=False)
    return run_dir, max(scores)


def _cross_check(cfg, out, mode):
    if mode == "folds":
        seed = cfg.get("search", {}).get("seed", 0)
        folds = _fold_crops(list_split(cfg, "train"), seed)
        runs = ((f"fold_{i}", seed, crops) for i, crops in enumerate(folds))
        # Folds report SOP validation Recall@1 only (section 3.2), so the moved-item check stays out.
        cfg = {key: value for key, value in cfg.items() if key not in ("extra_val", "selection")}
        cfg = {**cfg, "eval_protocol": "leave_one_out"}
    else:
        # Evaluation checks the recorded split files and identifies each run by its folder name.
        run_name = Path(cfg["run_dir"]).name
        runs = ((f"{run_name}-seed{seed}", seed, None) for seed in (0, 1, 2))

    scores, run_dirs = [], []
    for name, seed, crops in runs:
        settings = {**cfg, "training": {**cfg["training"], "seed": seed}}
        run_dir, score = _train_and_score(settings, out / name, crops)
        scores.append(score)
        run_dirs.append(str(run_dir))

    _write_json(
        out / f"{mode}.json",
        {"scores": scores, "mean": mean(scores), "std": stdev(scores), "run_dirs": run_dirs},
    )


def _leave_one_session_out(cfg, out):
    """Rung 8: train on all but one of our sessions, validate on the one left out, for each."""
    sessions = cfg.get("search", {}).get("loso_sessions")
    if not sessions:
        raise ConfigError(
            "search.loso_sessions: list the sessions to hold out in turn (for example s1, s2, s3)"
        )
    test = cfg["splits"].get("test")
    if isinstance(test, list) and set(sessions) & set(test):
        raise ConfigError("train-tune-on-validation: search.loso_sessions may not include a test session")
    folds = []
    for held_out in sessions:
        crops = {
            "train": list_crops(cfg, [s for s in sessions if s != held_out]),
            "val": list_crops(cfg, [held_out]),
        }
        run_dir, score = _train_and_score(cfg, out / f"held_out_{held_out}", crops)
        folds.append({"held_out": held_out, "recall_at_1": score, "run_dir": str(run_dir)})
    scores = [fold["recall_at_1"] for fold in folds]
    _write_json(out / "loso.json", {"folds": folds, "mean": mean(scores), "std": stdev(scores)})


def run_mode(cfg: dict, mode: str) -> Path:
    """Run one validation-only experiment from a loaded config."""
    check_config(_config_settings(cfg))
    _check_validation(cfg)
    if cfg.get("method", "fine_tune") != "fine_tune":
        raise ConfigError("Settings search and cross-checks need a fine_tune config")
    base = Path(cfg["run_dir"])
    out = base.with_name(f"{base.name}-{mode}")
    if mode == "search":
        if "search" not in cfg:
            raise ConfigError("search: add a search block to run settings search")
        _search(cfg, out)
    elif mode in ("folds", "seeds"):
        if mode == "folds" and cfg.get("label_rule") == "core50_object":
            raise ConfigError("folds: product folds are for SOP (rungs 3-7); rung 8 on CORe50 has none")
        _cross_check(cfg, out, mode)
    elif mode == "loso":
        if cfg.get("label_rule") == "core50_object":
            raise ConfigError("loso: rung 8 on CORe50 has no leave-one-session-out (Decision 24)")
        _leave_one_session_out(cfg, out)
    else:
        raise ConfigError("Mode must be search, folds, seeds or loso")
    return out


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", required=True)
    parser.add_argument("--mode", required=True, choices=("search", "folds", "seeds", "loso"))
    args = parser.parse_args()
    try:
        out = run_mode(load_config(args.config), args.mode)
    except (OSError, ValueError) as error:
        raise SystemExit(str(error)) from None
    print(f"Saved {args.mode} results to {out}")


if __name__ == "__main__":
    main()
