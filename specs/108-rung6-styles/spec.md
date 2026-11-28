# Feature Specification: Rung 6, how much to fine-tune

**Feature Branch**: `task/108-rung6-styles` · **Feature folder**: `specs/108-rung6-styles` · **Created**: 2026-11-28 · **Status**: Draft

**Input**: Phase 1.7, task 108: "Rung 6 (`train-ladder`): with the best loss from rung 5, compare last-2-blocks, full fine-tuning and LoRA with rank 4, 8 and 16, each with and without layer-wise learning-rate decay (0.65–0.9 per block). LoRA through the `peft` library or a small wrapper of our own (the plan decides; check the licence). One config per variant in `configs/rung6/`. Record the number of trained weights and the training time of each variant."

## In short

Rung 6 asks how much of DINOv2 should change: only the last 2 blocks, all of it, or small add-on matrices (LoRA) in every block. Each is tried with and without layer-wise learning-rate decay. That is 10 variants. Done means each variant has a config that trains end to end in tests, and every run records how many weights it trained and how long it took.

**Words used here**: see Phase 1.7 (full fine-tuning, LoRA, rank, LLRD). Also:
- **LoRA wrapper**: a small layer that keeps an existing linear layer frozen and adds `B·A·x × (alpha / rank)`, where `A` and `B` are small trainable matrices and `B` starts at zero (so training starts from the unchanged model).

## User Scenarios & Testing *(mandatory)*

### User Story 1 - LoRA (Priority: P1)

**Acceptance Scenarios**:

1. **Given** `model.lora: {rank: r, alpha: a}`, **When** the model is built, **Then** every transformer block's attention `qkv` layer is wrapped, only the LoRA matrices (and the head) are trainable, and the output before any training equals the unwrapped model's output.
2. **Given** rank 4, 8 and 16, **When** trainable weights are counted, **Then** the count grows with the rank exactly as `blocks × rank × (in + out)` for the wrapped layers, plus the head.

### User Story 2 - Layer-wise learning-rate decay (Priority: P1)

**Acceptance Scenarios**:

1. **Given** `training.llrd: d` and backbone learning rate `lr`, **When** the optimiser is built, **Then** block `i` of `n` (counting from 0) gets `lr × d^(n − 1 − i)`, the patch embedding and position tokens get `lr × d^n`, the final norm gets `lr`, and the head keeps `lr.head`. Only trainable weights are included.
2. **Given** `llrd: null`, **When** the optimiser is built, **Then** all backbone weights share `lr.backbone` (today's behaviour).

### User Story 3 - Ten variant configs with records (Priority: P1)

**Acceptance Scenarios**:

1. **Given** `configs/rung6/`, **When** it is listed, **Then** it has 10 configs (last2, full, lora_r4, lora_r8, lora_r16, each `_llrd` and plain). They share the same budget and the rung 5 baseline settings, and differ only in the keys that name the variant (checked by a test).
2. **Given** any run, **When** it finishes, **Then** `metadata.json` holds `trainable_params` and `total_params`, and `log.csv` and `scores` hold the seconds per epoch and the total training seconds.

### Edge Cases

- `model.lora` with `unfreeze_blocks` other than 0: refused (LoRA keeps the backbone frozen).
- `model.lora` with a ResNet-18 backbone: refused (no attention blocks).
- `llrd` outside 0.5–1.0: refused. Rung 6 uses 0.65–0.9, and 1.0 equals no decay.

## Requirements *(mandatory)*

| Requirement | Defined in | Shown to be met by |
|---|---|---|
| `train-ladder` (rung 6) | [docs/requirements.md §13](../../docs/requirements.md#13-training-and-evaluation) | User Stories 1–3 |

**Build-order step**: Phase 1.7 (task 108).

- **FR-001**: LoRA through our own small wrapper (`models/lora.py`), not `peft`: about 40 lines, no new dependency, readable by the team (plan decision).
- **FR-002**: `model.lora` optional `{rank: int ≥ 1, alpha: number > 0}`; `training.llrd` optional, null or a number in [0.5, 1.0].
- **FR-003**: `trainable_params`, `total_params` in the run record, plus training seconds in `log.csv`.
- **FR-004**: 10 configs in `configs/rung6/`. Their loss is rung 5's baseline (triplet with batch-hard, from rung 4) **until the rung 5 winner is known**. The team lead then changes the loss block in all 10 together; a comment at the top of each file says so.

### Gaps found

- The "best loss from rung 5" is not known until rung 5 runs on SOP. The configs start from the rung 4 loss and must be updated before the real rung 6 runs (FR-004). This is recorded, not guessed.

## Success Criteria *(mandatory)*

- **SC-001**: LoRA starts as the unchanged model (test) and trains only its matrices and the head.
- **SC-002**: LLRD learning rates match the formula (test).
- **SC-003**: All 10 configs pass the config check, and a fake LoRA run and a fake LLRD run train end to end.
