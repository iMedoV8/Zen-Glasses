# Implementation Plan: Rung 5, comparing five losses

**Branch**: `task/107-rung5-losses` | **Date**: 2026-11-28 | **Spec**: [spec.md](spec.md)

## In short

A loss factory with five entries: our own triplet loss, and four losses from `pytorch-metric-learning`. Small runner changes add ArcFace's class centres to the optimiser and two-view batches for SupCon. Five configs with one shared budget, a cross-check test, and a config-equality test.

## Technical Context

Python 3.12; torch, `pytorch-metric-learning` (MIT; added and locked by the orchestrator); no network in tests.

## Constitution Check

I–VI pass. Fair comparison enforced by a test (identical budgets); every loss's results kept.

## Privacy and security: rules touched

Downloads and licences: new dependency `pytorch-metric-learning` (MIT), recorded in the PR.

## Experiment integrity

| Question | Answer |
|---|---|
| Rung | 5: rung 4 setup with five losses |
| Splits | SOP train/val (as rung 4) |
| Leakage | Unchanged; validation only |
| Seeds and config | `configs/rung5/*.yaml`; identical `search` budgets; seeds 0–2 for the winner (task 106's seeds mode) |
| Metrics | Validation Recall@1 per loss |
| Report everything | All five search outputs kept |

## Performance: targets touched

None measurable here.

## Design decisions

1. **Factory** (`models/losses.py`): `make_loss(cfg, num_classes, embed_dim)` returns a small dataclass `LossBundle(fn, params, two_views)`, where `fn(emb, labels, generator)` returns a scalar.
   - `triplet`: our `batch_hard_triplet_loss` or `random_triplet_loss` by `training.miner`; margin from `loss_params.margin`, else `training.margin`.
   - `contrastive`: `losses.ContrastiveLoss(pos_margin, neg_margin)` with the library's default distance on L2-normalised fingerprints; no miner.
   - `multi_similarity`: `losses.MultiSimilarityLoss(alpha, beta, base)` plus `miners.MultiSimilarityMiner(epsilon)`.
   - `arcface`: `losses.ArcFaceLoss(num_classes, embed_dim, margin=math.radians(margin_degrees), scale)` (the config holds degrees; 3.0.4 takes radians); `params` = its parameters, trained with `training.lr.loss`.
   - `supcon`: `losses.SupConLoss(temperature)`; `two_views = True`.
2. **Miner key**: `training.miner` applies only to `triplet` (`batch_hard` or `random`). For the other losses it must be `none` (multi_similarity uses its own miner inside the bundle). The config check enforces this.
3. **Runner**: labels are contiguous indices of the training products (already so). If `two_views`, each crop is transformed twice and labels are repeated. ArcFace's params join the optimiser as a third group with `lr.loss` and the same schedule.
4. **Cross-check test**: `losses.TripletMarginLoss(margin=0.2, reducer=reducers.MeanReducer())` with `miners.BatchHardMiner()`, both using `distances.LpDistance(normalize_embeddings=True)`, equals our `batch_hard_triplet_loss` within 1e-5. (The library's default reducer averages only the non-zero triplets; `MeanReducer` matches ours.) If the library's batch-hard miner skips anchors differently, the test documents the exact match condition (for example, all anchors have a positive and a negative).
5. **Configs**: each `configs/rung5/<loss>.yaml` = `configs/rung4.yaml` with `rung: 5`, its own `run_name`, `loss`, `loss_params`, `miner` (`batch_hard` for triplet, `none` otherwise), `lr.loss: 1.0e-2` for arcface, and `search.space` = rung 4's space plus the loss's own entries (contrastive: `pos_margin` 0–0.5, `neg_margin` 0.3–1.5; triplet: `margin` 0.05–0.5; multi_similarity: `alpha` 1–5, `beta` 20–60, `base` 0.3–0.7; arcface: `margin` 10–40 degrees, `scale` 16–64; supcon: `temperature` 0.03–0.3). Exact ranges are recorded in each config; they follow §2.3's named settings.

## Test levels used

- Unit: `test_loss_factory.py` (each loss returns a finite scalar with gradients on a fake batch; ArcFace has parameters; SupCon reports two views; a one-batch check per loss: loss falls by at least 50% in 100 steps on a tiny model); `test_triplet_crosscheck.py`; `test_rung5_configs.py` (identical budgets; only allowed keys differ).
- Pipeline: a short fake run for `arcface` and `supcon` (the two that change the runner) through `train(cfg, run_dir)`.

## Project Structure

```text
src/zen_glasses/models/losses.py     # LossBundle, make_loss
src/zen_glasses/train/runner.py      # two views, loss params group
src/zen_glasses/common.py            # check_config: loss, loss_params, miner none, lr.loss
configs/rung5/{contrastive,triplet,multi_similarity,arcface,supcon}.yaml
tests/unit/test_loss_factory.py, test_triplet_crosscheck.py, test_rung5_configs.py; tests/pipeline/test_rung5_fake.py
```
