---

description: "Task list for task 106: settings search and cross-checks"
---

# Tasks: Settings search and cross-checks

**Input**: [plan.md](plan.md) (design decisions 1–6), [spec.md](spec.md). Optuna is already installed and locked by the orchestrator; do not edit `pyproject.toml` or `uv.lock`.

**Tests**: MANDATORY and first; each is seen to FAIL before its code. The `search` block is optional, so existing configs and inline test configs keep working. The `on_epoch` and `crops_override` arguments are optional keyword arguments with default `None`, so existing calls to `train` keep working. Existing test functions are not edited; new functions may be added to `tests/unit/test_config_check.py`.

## Phase 1: Tests first

- [x] T001 [P] `tests/unit/test_folds.py`: `product_folds` over 10 product ids with n = 3: disjoint, union = all, sizes 4/3/3, the same seed gives the same folds and a different seed gives different ones; `product_subset` with fraction 0.3 over 10 products keeps all pictures of exactly 3 products, seeded.
- [x] T002 [P] `tests/unit/test_overrides.py`: `apply_overrides` sets `training.lr.backbone` from `"lr.backbone"`, `training.batch.p`, and `training.weight_decay`; it does not change the input dict; an unknown key raises.
- [x] T003 New functions in `tests/unit/test_config_check.py` for the `search` block (FR-002): `trials` 1–20; `subset` in (0, 1]; `epochs` ≥ 1; `split` must be `val`; each `space` entry's `type` and bounds (`low < high`; `choice` needs a non-empty `values` list).
- [x] T004 `tests/pipeline/test_search_modes.py` (CPU, stand-in, `image_size` 32, a fake split-file set in `tmp_path` with about 8 products): search mode with 3 trials writes `trials.csv` (3 rows, settings inside the space), `best.json` and `best_config.yaml` (which passes `check_config`); folds mode writes `folds.json` with 3 scores, and its fold training lists never contain a held-out product (spy on `crops_override`); seeds mode writes `seeds.json` with 3 run folders; `test_train_tune_on_validation_search_refuses_test`: `search.split: test` and a config with `splits.val == splits.test` are both refused before training, and test pictures are never opened.

Run all four; see them FAIL.

## Phase 2: Code

- [x] T005 `src/zen_glasses/data/folds.py` (decision 3).
- [x] T006 `train/runner.py`: `on_epoch` and `crops_override` (decisions 1 and 3); the run record fingerprints overridden lists.
- [x] T007 `src/zen_glasses/train/search.py` (system.md §2 puts the Optuna search in `train/`) (decisions 2, 4–6), runnable as `python -m zen_glasses.train.search --config C --mode search|folds|seeds`.
- [x] T008 `check_config`: the `search` block (decision FR-002).
- [x] T009 [P] `search` blocks in `configs/rung3.yaml` and `rung4.yaml` (identical; space from training-and-data.md §3: `lr.backbone` log_float 1e-6–1e-4, `training.weight_decay` float 0.01–0.1, `training.batch.p` choice [16, 32, 64]; `trials: 20`, `subset: 0.3`, `epochs: 3`, `seed: 0`, `split: val`), and tiny identical blocks in `fake_rung3.yaml` and `fake_rung4.yaml` (3 trials, 1 epoch). `tests/unit/test_rung_configs.py` must still pass.

## Phase 3: Polish

- [x] T010 `docs/README.md`: the three search commands. Run `make format`, `make check`, `make smoke` (wall time), `make security`, and by hand `make smoke` then `search --config configs/fake_rung4.yaml --mode search`. Report exact results. Do not commit.
