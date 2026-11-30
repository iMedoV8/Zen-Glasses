# Feature Specification: The tuned rung 4 config

**Feature Branch**: `task/117-rung4-tuned-config` · **Feature folder**: `specs/117-rung4-tuned-config` · **Created**: 2026-11-30 · **Status**: Draft

**Input**: The review of the rung 4 settings search, which ran on the Legion at commit `4bfa250`. `RULES.md` needs a config in `configs/` for every reported number, and the folds must start from a committed config. The team lead asked for this change on 2026-11-30.

**The team lead's decision, 2026-11-30:** keep rung 4's current loss and report its likely bf16 rounding. Trial 11's settings stay.

## In short

The search chose trial 11. Its settings go into a config of their own, so that every fold and seed run records a commit that contains them. `configs/rung4.yaml` does not change.

## User Scenarios & Testing *(mandatory)*

1. **Given** `configs/rung4.yaml` and `configs/rung4_tuned.yaml`, **When** they are compared, **Then** only `run_name`, `training.lr.backbone` and `training.weight_decay` differ. Both tuned values match trial 11's exactly.
2. **Given** the tuned config, **When** it is checked and loaded, **Then** it is valid, uses `data_dir: datasets/sop`, and its run folder is `runs/rung4_tuned`.

## Requirements *(mandatory)*

| Requirement | Defined in | Shown to be met by |
|---|---|---|
| `train-ladder` (rung 4's tuned setting) | [docs/requirements.md §13](../../docs/requirements.md#13-training-and-evaluation) | Scenario 1 |
| `repeat-run-records` | [docs/requirements.md §13](../../docs/requirements.md#13-training-and-evaluation) | Scenarios 1 and 2 |

- **FR-001**: `configs/rung4_tuned.yaml` is `configs/rung4.yaml` with `run_name: rung4_tuned`, trial 11's backbone learning rate (`8.136691985241503e-05`) and its weight decay (`0.07921365240365517`). Batch size stays at 32 × 4. It keeps 20 epochs, patience 3, seed 0 and the search block. No number is rounded.
- **FR-002**: [docs/training-and-data.md §3](../../docs/training-and-data.md#3-how-training-runs) says how rung 4's bf16 loss must be reported.

## What these settings are, and are not

- Trial 11 had the highest validation Recall@1 of the 20 search trials (0.8511, reported by the Legion). That is **not rung 4's result**. The same validation set chose the settings. The trial used 3 epochs, one seed and 30% of the training products. Its training score was not repeated independently. Replaying the search's choices from the reported scores matched all 20 trials.
- The folds check how stable these settings are. They must not be used to change the settings. Their scores are **"held-out fold Recall@1"**, and must not be compared with validation Recall@1: each fold searches about 18,000 pictures, and validation has 5,896. Each fold also picks its best epoch on the products it scores, so none is an independent test. Fold 0 holds out all 3,057 products the search trained on. Folds 1 and 2 hold out none.
- **bf16:** rung 4's loss is calculated inside autocast, where its similarity matrix should use bf16. Rung 3's loss should use float32. PyTorch 2.15's CUDA lists say this, and CPU autocast does the same, but it was not run on CUDA. In a small CPU check without training, gradients for the fingerprints pointed mostly the same way in float32 and bf16: the average match was 0.965–0.985, where 1 is identical. The match was weaker when the loss was very low. **The effect on Recall@1 was not measured.** Any difference between rungs 3 and 4 may therefore not come only from batch-hard mining.

## Success Criteria *(mandatory)*

- **SC-001**: The new test fails without the config and passes with it. No existing test changes.
- **SC-002**: `make check`, `make smoke` and `make security` pass.

## Out of scope

Starting any training. Changing the loss, the search range, the fold seed or `configs/rung4.yaml`. Seed-run records (task 118). The table of all 20 trials: it needs the epoch scores from the Legion's console log, which are not here, so it is added with the results.
