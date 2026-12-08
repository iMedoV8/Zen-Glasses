# Task 129: Rung 6 configs take the rung 5 winner, with 10 trials

> **In short.** Before any rung 6 job, the ten rung 6 configs take rung 5's winner loss (triplet with its tuned margin) and 10 search trials each instead of 20. The team lead decided both on 8 December 2026, before any rung 6 score, to finish the training ladder by Saturday 12 December. Configs, one test and documents only; no code changes.

Requirements: `train-ladder` ([requirements](../../docs/requirements.md)). Decision 21 in [design](../../docs/design.md#decisions), changed on 8 December 2026.

## What it must do

1. All ten `configs/rung6/*.yaml` use the loss block of `configs/rung5/triplet_tuned.yaml` (loss, margin, `loss_params`, miner). The configs' own header asked for this once rung 5's winner was known.
2. Each sets `search.trials: 10`.
3. The ten still differ only in their own variant keys (existing test).
4. Documents that said 20 trials for rung 6, or told readers to copy the winner's loss later, say what is now true. They also say that 10 trials keep Optuna's TPE sampler in its random start-up phase, so rung 6's searches are random searches with median pruning.

## Tests

`tests/unit/test_rung6_configs.py::test_rung6_uses_the_rung5_winner_loss_and_ten_trials`, written first and seen failing.

## Rules touched

- **Experiments:** decided before any rung 6 score; every version keeps the same budget; validation only. The rung 5 jobs that are running use their own uploaded package, so this change cannot affect them.
- **Privacy:** none (configs and documents).
- **Speed targets:** "One ladder rung trains in under 3 hours": fewer trials make rung 6 shorter. Not measured yet.
