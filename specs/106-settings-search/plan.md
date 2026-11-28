# Implementation Plan: Settings search and cross-checks

**Branch**: `task/106-settings-search` | **Date**: 2026-11-28 | **Spec**: [spec.md](spec.md)

## In short

A `search` package with three modes on top of `train(cfg, run_dir, on_epoch=…)`. Optuna is added as a dependency by the orchestrator before implementing. Folds and subsets are pure functions over product ids, tested for disjointness.

## Technical Context

Python 3.12; torch, optuna (MIT, added with `uv add optuna` by the orchestrator), pyyaml. Tests on CPU, stand-in, tiny `tmp_path` data; no network.

## Constitution Check

I–VI pass. Principle III is the point of this task: validation only, every trial kept, folds class-disjoint, seeds reported with spread.

## Privacy and security: rules touched

Downloads and licences: new dependency `optuna` (MIT). The licence is recorded in the PR.

## Experiment integrity

| Question | Answer |
|---|---|
| Rungs | Tuning for rungs 3–7 (configs 3 and 4 get spaces now; 5–7 when built) |
| Splits | Search: seeded 30% of SOP train products → SOP val. Folds: 3 class-disjoint folds of SOP train products (val and test unused). Seeds: full train → SOP val |
| Leakage | The launcher refuses `search.split: test` and any config whose val split equals its test split; folds never open SOP val/test; a test makes test pictures raise |
| Seeds and config | `search.seed` for sampler, subset and folds; run seeds 0, 1, 2 for the final setting |
| Metrics | Validation Recall@1 (objective); mean and standard deviation over folds and seeds |
| Report everything | `trials.csv` keeps pruned and failed trials too |

## Performance: targets touched

`speed-rung-training`: the search is the costliest step (3–6 h per rung, training-and-data.md §3.3); pruning and the subset are the levers. Not measurable here.

## Design decisions

1. **Callback**: `train(cfg, run_dir=None, on_epoch=None)`. After each validation, `on_epoch(epoch, recall_at_1) -> bool`; true stops training. The frozen methods ignore it.
2. **Overrides**: `apply_overrides(cfg, {"lr.backbone": 3e-5, "training.batch.p": 32}) -> new cfg` (deep copy), dotted keys resolved from the top level and from `training.` (so `lr.backbone` means `training.lr.backbone`). An unknown key raises. Check the result with `check_config`.
3. **Subset and folds** (`data/folds.py`): `product_subset(crops, fraction, seed)` keeps all pictures of a seeded `ceil(fraction × products)` products. `product_folds(product_ids, n, seed)` uses a seeded permutation and `np.array_split`, as in the Phase 1.5 sketch. Folds over training crops become in-memory split lists, so the runner needs a way to take crop lists instead of reading splits. Add `train(..., crops_override={"train": [...], "val": [...]})`, used only by search modes; the run record then fingerprints those lists.
4. **Search mode**: an in-memory Optuna study with `TPESampler(seed=search.seed)` and `MedianPruner(n_warmup_steps=1)`. Each trial gets `run_dir = runs/<run>-search/trial_<n>/`, `training.epochs = search.epochs` and `patience: null`. It calls `trial.report` in `on_epoch` and raises `TrialPruned` when told. `trials.csv` is rewritten after every trial; `best.json` and `best_config.yaml` are written at the end.
5. **Folds and seeds modes**: as in the spec, writing `folds.json` and `seeds.json` (`scores`, `mean`, `std`, `run_dirs`).
6. **Refusal**: in all three modes, refuse if `search.split != "val"` or `splits.val == splits.test`. The error message names `train-tune-on-validation`.

## Test levels used

- Unit: `test_folds.py` (disjoint, cover all, sizes, seeded); `test_overrides.py`; config-check additions for `search`.
- Pipeline: `test_search_modes.py`: fake split-file data, a stand-in, 3 trials of 1–2 epochs, `trials.csv` with 3 rows, `best_config.yaml` loads and passes `check_config`; folds mode writes 3 scores with no picture of a held-out product in its training lists; seeds mode writes 3 run folders; `test_train_tune_on_validation_search_refuses_test`.

## Project Structure

```text
src/zen_glasses/train/search.py (python -m zen_glasses.train.search)   # modes, overrides, refusal
src/zen_glasses/data/folds.py                             # product_subset, product_folds
src/zen_glasses/train/runner.py                           # on_epoch, crops_override
src/zen_glasses/common.py                                 # check_config: search block
configs/rung3.yaml, rung4.yaml, fake_rung3.yaml, fake_rung4.yaml   # + search blocks
tests/unit/test_folds.py, test_overrides.py; tests/pipeline/test_search_modes.py
```

Note: `tests/unit/test_rung_configs.py` (task 105) compares rung 3 and rung 4; their `search` blocks must be identical so that test still passes.
