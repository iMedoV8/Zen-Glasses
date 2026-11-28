# Implementation Plan: Rung 4, batch-hard mining

**Branch**: `task/105-rung4-hard-mining` | **Date**: 2026-11-28 | **Spec**: [spec.md](spec.md)

## In short

Split the batch-hard loss into a visible miner (`hardest_pairs`) and the hinge, test the miner on a hand-made batch, and add rung 4 configs that differ from rung 3 only in the miner.

## Technical Context

Python 3.12, torch; no new dependency; CPU tests, no network.

## Constitution Check

I–VI pass. The fair comparison is enforced by a test on the config difference.

## Privacy and security: rules touched

None.

## Experiment integrity

| Question | Answer |
|---|---|
| Rung | 4: rung 3 + batch-hard mining |
| Splits | SOP `splits/sop_v1/` train/val (as rung 3) |
| Leakage | Unchanged (validation only) |
| Seeds and config | `configs/rung4.yaml`, seed 0; the search, folds and seeds 0–2 come in task 106 |
| Metrics | As rung 3 |
| Baseline | Rung 3, same split and scores |

## Performance: targets touched

None.

## Design decisions

1. `hardest_pairs(emb, labels)`: cosine distance as in today's loss (`sqrt(clamp(2 − 2·sim, 1e-12))`). For each anchor: the positive mask is the same label minus the diagonal, and the negative mask is a different label. Keep anchors where both masks have at least one entry. The positive index is the argmax of distance over positives, and the negative index the argmin over negatives. Returns three index tensors.
2. `batch_hard_triplet_loss(emb, labels, margin)` = mean of `relu(d[a,p] − d[a,n] + margin)` over the kept anchors, and 0 (a tensor with grad) when none are kept. Existing tests must give the same values.
3. `tests/unit/test_rung_configs.py::test_rung4_differs_from_rung3_only_in_miner` loads both YAML files raw and compares them key by key, allowing only `rung`, `run_name` and `training.miner`. The same check covers `fake_rung4` against `fake_rung3`.

## Test levels used

Unit: `test_hardest_pairs.py` (hand-made 1-D-like unit vectors with known distances; a single-label anchor skipped; an all-same-label batch gives loss 0); `test_rung_configs.py`. Existing `test_triplet_loss.py` unchanged.

## Project Structure

```text
src/zen_glasses/models/losses.py      # hardest_pairs; batch_hard_triplet_loss uses it
configs/rung4.yaml, configs/fake_rung4.yaml
tests/unit/test_hardest_pairs.py, tests/unit/test_rung_configs.py
```
