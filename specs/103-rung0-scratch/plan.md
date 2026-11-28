# Implementation Plan: Rung 0, training from scratch

**Branch**: `task/103-rung0-scratch` | **Date**: 2026-11-28 | **Spec**: [spec.md](spec.md)

## In short

We make the fine-tuning runner use `list_split` and the shared validation scorer from task 102, and add four small training options: random miner, standard augmentation, patience and full-pass epochs. We also add a curves picture and the rung 0 configs. Tests: one-batch learning, random-miner rules, early stopping on a scripted sequence, and the fine-tune path on both data layouts.

## Technical Context

**Language/Version**: Python 3.12 · **Dependencies**: torch, torchvision, matplotlib (present); none new
**Storage**: `runs/<run>/`: + `curves.png` · **Testing**: pytest, stand-in or tiny model, `tmp_path` data, CPU
**Constraints**: no network; existing test functions unchanged; brain folders import no training code

## Constitution Check

I–VI pass. Validation only; test never opened (tested); run record kept; simple options in the existing config shape.

## Privacy and security: rules touched

None. No new data, download or upload. Rung 0 has random weights, so nothing is downloaded at all.

## Experiment integrity

| Question | Answer |
|---|---|
| Rung | 0: ResNet-18 from random weights, triplet m = 0.2, random triplets, standard augmentation |
| Splits | SOP `splits/sop_v1/` train/val (class-disjoint, task 201) |
| Leakage | Early stopping and checkpoint choice use validation only. `test_train_tune_on_validation_fine_tune` makes test pictures raise if opened |
| Seeds and config | `configs/rung0.yaml`, seed 0; the run record as in task 101 |
| Metrics | Validation Recall@1 (leave-one-out on SOP) per epoch; Recall@5 at the best epoch |
| Baseline | Rung 1 (frozen DINOv2) on the same split |

## Performance: targets touched

`speed-rung-training` (one rung under 3 hours) can only be measured in a notebook on SOP. Not measured here; the plan says what to report when it is run.

## Design decisions

1. **Validation scorer**: one function `score_validation(embed_fn, cfg, crops_by_split) -> dict` in `train/frozen.py` (or a new `train/validation.py`), shared by frozen rungs and fine-tuning. It returns Recall@1, Recall@5, queries and dropped for the configured protocol. The fine-tune loop calls it every epoch.
2. **Random miner**: `random_triplet_loss(emb, labels, margin, generator)` in `models/losses.py`. For each anchor with at least one positive, one random positive (not itself) and one random negative, then mean hinge `max(0, d(a,p) − d(a,n) + m)` with **exactly the distance `batch_hard_triplet_loss` uses** (Euclidean distance between unit vectors, `sqrt(clamp(2 − 2·sim, 1e-12))`), so rungs 0, 3 and 4 share one margin meaning. It is seeded by a `torch.Generator` from the training seed.
3. **Augmentation**: `train_transform(size, kind="standard")` = `RandomResizedCrop(size, scale=(0.6, 1.0))`, `RandomHorizontalFlip()`, `ColorJitter(0.2, 0.2, 0.2)`, then tensor and normalise. Config `training.augment` accepts only `standard` (with "head_camera is not built yet (task 109)").
4. **Early stopping**: `should_stop(history: list[float], patience: int | None) -> bool` in `train/runner.py`: true when the last `patience` epochs did not improve on the best value before them (best at epoch 1, patience 2 → stop after epoch 3), as the spec and T002/T005 say. The loop breaks on it; `best.pt` is already saved on improvement.
5. **Full pass**: `batches_per_epoch: null` → `len(train_crops) // (p * k)`, at least 1.
6. **Gallery-only extras**: the threshold and memory galleries are made exactly when the effective `eval_protocol` is `gallery` (whatever the data layout). With `leave_one_out` they are skipped, and a log line says so. Snapshots: up to 400 validation pictures, both layouts.
7. **Curves**: `curves.png` with two panels (training loss; validation Recall@1), matplotlib with the `Agg` backend.

## Test levels used

- Unit: `test_random_miner.py`; `test_should_stop.py`; `test_one_batch.py` (model learns one batch by heart); config-check additions (new functions).
- Pipeline: `test_fine_tune_layouts.py`: fine-tuning with the stand-in on session data and on a split-file set, `curves.png` written, early stopping stops before `epochs`, test split never opened.

## Project Structure

```text
src/zen_glasses/common.py        # check_config: miner random, augment, patience, batches_per_epoch null; train_transform(kind)
src/zen_glasses/models/losses.py # + random_triplet_loss
src/zen_glasses/train/runner.py  # list_split, score_validation, miner choice, should_stop, curves, session-only extras
configs/rung0.yaml, configs/fake_rung0.yaml
tests/unit/test_random_miner.py, test_should_stop.py, test_one_batch.py
tests/pipeline/test_fine_tune_layouts.py
```
