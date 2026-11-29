# Feature Specification: Rung 3, fine-tuning the last 2 blocks

**Feature Branch**: `task/104-rung3-fine-tune` · **Feature folder**: `specs/104-rung3-fine-tune` · **Created**: 2026-11-28 · **Status**: Draft

**Input**: Phase 1.4, task 104: "Rung 3 (`train-ladder`): DINOv2-small with the last 2 blocks unfrozen, plus the projection head to 128 numbers; triplet loss with random triplets; AdamW, head learning rate 1e-3, backbone 1e-5, weight decay 0.05, cosine schedule with 1 warm-up epoch; settings from `docs/training-and-data.md` §3. Config `configs/rung3.yaml`. Same early stopping, checkpoints and curves as rung 0."

> **Later change.** Task 113 changed [Decision 2](../../docs/design.md#decisions) to DINOv3-small (`dinov3_small`, `vit_small_patch16_dinov3.lvd1689m`). `configs/rung3.yaml` uses it; the DINOv2 wording below is how this task was first written.

## In short

Rung 3 shows what fine-tuning adds over the frozen model (rung 1): DINOv2's last 2 blocks and a new head learn from SOP. Most of it already exists (model parts from task 101, random triplets, early stopping and curves from task 103). This task adds the learning-rate schedule (one epoch of warm-up, then a cosine decay) and mixed precision on NVIDIA GPUs, plus the rung 3 config. Done means `configs/rung3.yaml` is ready for SOP, its fake twin runs in tests, and the schedule is proven by a test.

**Words used here**:
- **Warm-up**: the learning rate starts at 10% and rises to its full value over the first epoch, so the new head does not jolt the pretrained blocks.
- **Cosine schedule**: after warm-up, the learning rate falls smoothly along a cosine curve towards zero by the last planned step.
- **Mixed precision (bfloat16)**: doing most maths in 16-bit numbers on an NVIDIA GPU, so training is faster and uses less memory with almost no loss of accuracy. Used only where it is supported (CUDA); on Apple MPS and CPU the run stays in 32-bit.

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Train rung 3 from its config (Priority: P1)

`python -m zen_glasses.train --config configs/rung3.yaml` fine-tunes DINOv2-small's last 2 blocks and the head on SOP, with two learning rates, the schedule, early stopping (patience 3), `best.pt`, `log.csv` and `curves.png`.

**Acceptance Scenarios**:

1. **Given** `training.schedule: {kind: cosine, warmup_epochs: 1}`, **When** training runs, **Then** each parameter group's learning rate starts at 10% of its value, reaches 100% after one epoch's batches, then follows a cosine curve towards 0 at the last planned step.
2. **Given** `schedule: {kind: constant}`, **When** training runs, **Then** the learning rates never change (rung 0's behaviour).
3. **Given** the head and the backbone, **When** the optimiser is built, **Then** the head uses `lr.head` and the trainable backbone weights use `lr.backbone`, and frozen weights are not given to the optimiser.
4. **Given** `training.mixed_precision: bf16` on a machine without CUDA, **When** training runs, **Then** it runs in 32-bit and logs that bf16 was skipped. On CUDA it uses bfloat16 autocast.
5. **Given** a finished run, **When** `log.csv` is opened, **Then** it also records the head learning rate at the end of each epoch.

### Edge Cases

- Early stopping ends the run before the planned last step: fine, since the schedule is planned for `epochs` and stopping only cuts it short.
- `warmup_epochs: 0` means no warm-up.

## Requirements *(mandatory)*

### Requirements covered

| Requirement | Defined in | Shown to be met by |
|---|---|---|
| `train-ladder` (rung 3) | [docs/requirements.md §13](../../docs/requirements.md#13-training-and-evaluation) | User Story 1; `configs/rung3.yaml` |
| `repeat-run-records` | [docs/requirements.md §13](../../docs/requirements.md#13-training-and-evaluation) | The schedule and precision are part of the recorded config |

**Decisions relied on**: Decision 2 (DINOv2-small); Decision 11 (notebook GPU runs: bf16 matters there).

**Build-order step**: Phase 1.4 (task 104).

### Functional Requirements

- **FR-001**: `training.schedule`: `{kind: constant}` or `{kind: cosine, warmup_epochs: int ≥ 0}`. It is **optional**; when it is missing the run behaves as `{kind: constant}`, so existing configs and existing tests that build configs inline keep working unchanged. The value used is written into the run record.
- **FR-002**: The schedule steps once per batch, and is computed from the planned number of batches (`epochs × batches per epoch`).
- **FR-003**: `training.mixed_precision`: `none` or `bf16` (bf16 used only on CUDA; logged otherwise). **Optional**, default `none`.
- **FR-004**: `log.csv` gains `lr_head`.
- **FR-005**: `configs/rung3.yaml`: SOP split files, `dinov2_small` pretrained, `unfreeze_blocks: 2`, `embed_dim: 128`, triplet margin 0.2, `miner: random`, `augment: standard`, P × K = 32 × 4, a full pass per epoch, up to 20 epochs, patience 3, `lr: {head: 1.0e-3, backbone: 1.0e-5}`, `weight_decay: 0.05`, cosine with 1 warm-up epoch, `mixed_precision: bf16`, seed 0, `image_size: 224`. Plus `configs/fake_rung3.yaml` (stand-in, fake data, cosine schedule).

### Gaps found

None.

## Success Criteria *(mandatory)*

- **SC-001**: A unit test checks the learning rate at the start, end of warm-up, middle and end of a schedule, for both groups.
- **SC-002**: Rung 3's fake twin runs end to end in tests; `make smoke` stays under 5 minutes.
