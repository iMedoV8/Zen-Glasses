# Feature Specification: Settings search and cross-checks

**Feature Branch**: `task/106-settings-search` · **Feature folder**: `specs/106-settings-search` · **Created**: 2026-11-28 · **Status**: Draft

**Input**: Phase 1.5, task 106: "Settings search and cross-checks (`train-tune-on-validation`): Optuna with the TPE sampler and the median pruner, at most 20 trials per rung, on 30% of the SOP training products, objective = validation Recall@1; the search space is stored in each rung's config. The launcher refuses `split: test` in search mode. For a rung's final setting: 3 class-disjoint folds over the training products (mean and spread of validation Recall@1), then seeds 0, 1 and 2. Settings and results of every trial are saved in the run folder. Details: `docs/training-and-data.md` §3.1–3.2."

## In short

Every rung from 3 up chooses its settings (learning rate, weight decay, batch shape …) by an automatic search that only ever looks at validation data. It then shows the chosen setting is stable: across 3 folds of the training products, and across 3 seeds. This is the tuning and cross-validation part of the grade. Done means one command runs each of the three steps for any rung config, every trial is saved, and a test proves the test split cannot be used.

**Words used here**:
- **Optuna, trial, TPE, median pruner**: Optuna tries up to 20 settings (trials); TPE picks the next setting from what worked so far; the median pruner stops a trial early when it is worse than the median of earlier trials at the same epoch.
- **Class subset**: the search trains on a fixed, seeded 30% of the training products, to fit the time budget.
- **Class-disjoint folds**: the training products are split into 3 groups. Each group in turn is held out as validation while the model trains on the other two, so no product is in both.
- **Seeds 0, 1, 2**: the final setting trained three times with different random starts; the report gives the mean and spread.

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Search a rung's settings on validation only (Priority: P1)

`python -m zen_glasses.train.search --config configs/rung4.yaml --mode search` runs at most `search.trials` trials. Each trial trains on the seeded product subset with short epochs, reports validation Recall@1 each epoch, and may be pruned. Every trial's settings and result go into `runs/<run>-search/`, and the best setting into `best.json`.

**Acceptance Scenarios**:

1. **Given** a config with a `search` block, **When** the search runs, **Then** each trial's settings come only from the declared search space, and `trials.csv` lists every trial (number, settings, state complete or pruned, best validation Recall@1, epochs run).
2. **Given** `search.split: test`, or a search where the validation split is the test split, **When** the launcher starts, **Then** it refuses before training (`train-tune-on-validation`).
3. **Given** the same config and seed, **When** the search's product subset is drawn twice, **Then** it is the same products.
4. **Given** a finished search, **When** `best.json` is read, **Then** it holds the best trial's settings and score, and `best_config.yaml` is the rung config with those settings applied.

### User Story 2 - 3-fold cross-check of a setting (Priority: P1)

`--mode folds --config <best_config.yaml>` splits the training products into 3 seeded, class-disjoint folds. For each fold it trains on the other two and scores on the held-out fold, then saves each fold's Recall@1 and the mean and spread to `folds.json`.

**Acceptance Scenarios**:

1. **Given** the training products, **When** folds are made, **Then** every product is in exactly one fold, the folds differ in size by at most one product, and no picture of a held-out product is trained on (tested).
2. **Given** a folds run, **When** it finishes, **Then** `folds.json` has three scores, their mean and standard deviation, and the SOP validation and test splits are not opened.

### User Story 3 - Seeds 0, 1 and 2 (Priority: P1)

`--mode seeds --config <best_config.yaml>` trains the full setting with seeds 0, 1 and 2 (each a normal run folder with its run record), then saves the three validation scores, the mean and spread to `seeds.json`.

### Edge Cases

- A config without a `search` block, in search mode: refused with a plain message.
- A search-space key that does not exist in the config: refused before any trial.
- An interrupted search: the trials so far are already in `trials.csv` (written after each trial).

## Requirements *(mandatory)*

| Requirement | Defined in | Shown to be met by |
|---|---|---|
| `train-tune-on-validation` | [docs/requirements.md §13](../../docs/requirements.md#13-training-and-evaluation) | US1 scenario 2; `test_train_tune_on_validation_search_refuses_test` |
| `train-ladder` (tuning and cross-checks for rungs 3–7) | [docs/requirements.md §13](../../docs/requirements.md#13-training-and-evaluation) | User Stories 1–3 |
| `repeat-run-records` | [docs/requirements.md §13](../../docs/requirements.md#13-training-and-evaluation) | Every trial, fold and seed run writes its run record |

**Build-order step**: Phase 1.5 (task 106).

- **FR-001**: New module `zen_glasses.train.search` with `--mode search | folds | seeds`. It uses Optuna (MIT licence) with `TPESampler(seed)` and `MedianPruner()`.
- **FR-002**: The config gains an optional `search` block: `trials` (≤ 20), `subset` (fraction of training products, default 0.3), `epochs` (per trial), `seed`, `split: val` (the only allowed value), and `space`, a map from dotted config key to `{type: log_float | float | int | choice, …}`.
- **FR-003**: The training runner gains an optional per-epoch callback (the epoch and validation Recall@1), which can ask it to stop. The search uses it to report to Optuna and prune.
- **FR-004**: Product subsets and folds come from `data/folds.py` (`product_subset`, `product_folds`), seeded and class-disjoint.
- **FR-005**: Outputs in `runs/<run_name>-search/`, `-folds/` and `-seeds/`: `trials.csv`, `best.json`, `best_config.yaml`, `folds.json`, `seeds.json`, and each underlying run folder.
- **FR-006**: The search spaces of training-and-data.md §3 go into `configs/rung3.yaml` and `rung4.yaml` (backbone learning rate log-uniform 1e-6–1e-4; weight decay 0.01–0.1; P ∈ {16, 32, 64}). The fake twins get tiny spaces and 2–3 trials for tests.

### Gaps found

None.

## Success Criteria *(mandatory)*

- **SC-001**: A fake-data search with 3 trials, folds and seeds each finish in tests in under 1 minute on CPU.
- **SC-002**: The refusal test passes.
- **SC-003**: Fold disjointness is proven by a test.
