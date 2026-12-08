# Task 131: Rung 6 tuned configs for the full runs

> **In short.** All ten rung 6 searches have finished on AWS. Each version now gets a full-run config that is its own rung 6 config with only the values its search chose (backbone learning rate, weight decay, products per batch, and layer-wise decay for the `_llrd` versions). This follows Decision 21 (one full run for every version, using its best search settings) and repeats what task 125 did for rung 5. Configs, one test and this page only; no code changes.

Requirements: `train-ladder`, `train-tune-on-validation` ([requirements](../../docs/requirements.md)).

## What it must do

1. `configs/rung6/<version>_tuned.yaml` for all ten versions, copied from that search job's `best_config.yaml`. Only `data_dir` (the job's path becomes `datasets/sop`) and `run_name` (`rung6_<version>_tuned`) differ.
2. Each passes `check_config` and SageMaker's `validate_config` for `train`, `folds` and `seeds`.
3. No score is read or written: `best_config.yaml` holds settings only.

Search jobs: `zen-rung6-a-<version>-search`, except LoRA rank 4 with and without decay, which ran as `zen-rung6-b-…` on other computer sizes because AWS had no free ml.g6.2xlarge (same code, settings and graphics card; the team lead approved the move on 8 December 2026). Computers used: `last2` and `last2_llrd` and `lora_r4` on ml.g6.xlarge; `full`, `full_llrd` on ml.g6.2xlarge; `lora_r8`, `lora_r8_llrd`, `lora_r16`, `lora_r16_llrd` and `lora_r4_llrd` on ml.g6.4xlarge. The three sizes share one NVIDIA L4 GPU ([task 119 rule 1](../119-sagemaker-training/spec.md), changed on 8 December 2026).

## Tests

`tests/unit/test_rung6_configs.py`: `test_rung6_tuned_config_changes_only_searched_values` (one per version), and `test_rung6_has_ten_variants` now also expects the ten `_tuned` files. Written first and seen failing (11 failures).

## Rules touched

- **Experiments:** the full-run settings come from validation-only searches; the winner is chosen later by the average of SOP validation and the moved-item check (Decision 24). Commit rule (Decision 21): within rung 6, only new configs, documents and tests change; `src/`, `uv.lock` and splits are identical to `8ff0a03`.
- **Privacy:** none. **Speed targets:** none.
