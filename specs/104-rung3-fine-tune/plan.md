# Implementation Plan: Rung 3, fine-tuning the last 2 blocks

**Branch**: `task/104-rung3-fine-tune` | **Date**: 2026-11-28 | **Spec**: [spec.md](spec.md)

## In short

A small `make_scheduler` and `autocast_context` in the training folder, two new required config keys (with backwards-compatible values added to existing configs), an `lr_head` column, and the rung 3 configs. Tests check the schedule's numbers and the precision fallback.

## Technical Context

Python 3.12; torch (`torch.optim.lr_scheduler.LambdaLR`, `torch.autocast`); no new dependency. Tests on CPU with the stand-in; no network.

## Constitution Check

I–VI pass. Validation only (unchanged); the config records the schedule and precision; a small, plain implementation.

## Privacy and security: rules touched

None.

## Experiment integrity

| Question | Answer |
|---|---|
| Rung | 3: DINOv2-small, last 2 blocks + head, triplet with random triplets, standard augmentation |
| Splits | SOP `splits/sop_v1/` train/val |
| Leakage | Unchanged from task 103: validation only, test never opened |
| Seeds and config | `configs/rung3.yaml`, seed 0 |
| Metrics | Validation Recall@1 (leave-one-out) per epoch; Recall@5 at the best epoch |
| Baseline | Rung 1 (and rung 0) on the same split; the phase's "Done when" asks whether rung 3 beats rung 1 |

## Performance: targets touched

`speed-rung-training` can be measured only in a notebook. bf16 on CUDA is the main speed lever, and the run time is in `log.csv` (epoch seconds) for the report.

## Design decisions

1. `train/schedule.py`: `make_scheduler(optimizer, schedule_cfg, batches_per_epoch, epochs) -> LambdaLR`. Factor: warm-up linear from 0.1 at step 0 to 1.0 at step `warmup_steps` (factor = 0.1 + 0.9 × step / warmup_steps) over `warmup_epochs × batches_per_epoch` steps, then `0.5 × (1 + cos(π × progress))` with `progress = (step − warmup_steps) / (total_steps − warmup_steps)`, so the factor is 1.0 at the end of warm-up, 0.5 halfway and 0.0 at `total_steps`; constant → 1.0. The same factor applies to every parameter group, so the ratio head : backbone stays fixed.
2. `autocast_context(device, mode)`: `torch.autocast("cuda", dtype=torch.bfloat16)` when mode is `bf16` and the device is CUDA; otherwise `contextlib.nullcontext()`, and the runner logs once that bf16 was skipped.
3. The runner calls `scheduler.step()` after each `optimizer.step()`, wraps the forward and loss in the autocast context, and writes `lr_head` (the head group's learning rate at the end of the epoch) in `log.csv` and `curves.png` (a third small panel is fine but not required).
4. `check_config`: `schedule` and `mixed_precision` are **optional** keys under `training`, defaulting to `{kind: constant}` and `none` (existing configs and inline test configs keep working). When present they are checked strictly. `configs/rung0.yaml` gets `schedule: {kind: constant}` written out, so rung 0's constant rate is explicit.

## Test levels used

- Unit: `test_schedule.py` (factors at step 0, end of warm-up, halfway through the cosine, last step; two groups keep their ratio; constant stays 1.0; `warmup_epochs: 0`); `test_autocast.py` (CPU + bf16 gives a null context and a warning flag; CPU + none gives a null context). New config-check functions.
- Pipeline: `fake_rung3.yaml` trains end to end through `train(cfg, run_dir)` with `lr_head` in `log.csv`, decreasing after warm-up.

## Project Structure

```text
src/zen_glasses/train/schedule.py   # new: make_scheduler, autocast_context
src/zen_glasses/train/runner.py     # scheduler step, autocast, lr_head
src/zen_glasses/common.py           # check_config: schedule, mixed_precision
configs/rung3.yaml, configs/fake_rung3.yaml; existing configs gain the two keys
tests/unit/test_schedule.py, tests/unit/test_autocast.py, tests/pipeline/test_rung3_fake.py
```
