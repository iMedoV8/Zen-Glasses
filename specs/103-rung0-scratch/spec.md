# Feature Specification: Rung 0, training from scratch

**Feature Branch**: `task/103-rung0-scratch`

**Feature folder**: `specs/103-rung0-scratch`

**Created**: 2026-11-28

**Status**: Draft

**Input**: Phase 1.4, task 103: "Rung 0 (`train-ladder`): ResNet-18 from random weights, triplet loss with margin 0.2, random triplets, the standard augmentation in `docs/training-and-data.md` §2.4; config `configs/rung0.yaml`; early stopping on validation Recall@1 with patience 3; the best checkpoint saved in `runs/`; the loss and validation Recall@1 per epoch saved as a CSV and a plot. Add a one-batch test on fake data that checks the loss falls."

## In short

Rung 0 shows what pretraining is worth: the same task, but a ResNet-18 that starts from random weights. To run it on SOP, the fine-tuning runner must read split files and score validation with leave-one-out search, as rungs 1–2 already do. It also gets the pieces every later rung needs: random triplets, the standard augmentation from the docs, early stopping, a full pass per epoch, and a curves picture. Done means rung 0 runs from `configs/rung0.yaml` on SOP once the split files exist, its fake-data twin runs in tests, and a one-batch test proves the model can learn.

**Words used here**:
- **Random triplets**: for each picture in a batch, one random picture of the same item and one random picture of a different item. Compare batch-hard mining (rung 4), which picks the hardest ones.
- **Early stopping**: stop when validation Recall@1 has not improved for `patience` epochs, keeping the best checkpoint.
- **One-batch check**: train on one fixed batch only. A correct model and loss drive the loss close to zero; if not, there is a bug (AGENTS.md: "no fix before a failing reproduction").
- **Standard augmentation**: random resized crop (scale 0.6–1.0), horizontal flip, colour jitter 0.2 (training-and-data.md §2.4).

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Train rung 0 from its config (Priority: P1)

`python -m zen_glasses.train --config configs/rung0.yaml` trains ResNet-18 from random weights on SOP with random triplets. It stops early when validation Recall@1 stops improving for 3 epochs, and saves the best checkpoint, `log.csv` and `curves.png`.

**Acceptance Scenarios**:

1. **Given** split-file data, **When** fine-tuning runs, **Then** it trains on the train split and scores validation by leave-one-out search every epoch (the same metric as rung 1).
2. **Given** validation Recall@1 that does not improve for `patience` epochs, **When** training continues, **Then** it stops, and `best.pt` is the best epoch's model.
3. **Given** a finished run, **When** the folder is opened, **Then** `log.csv` has epoch, loss and validation Recall@1, and `curves.png` plots both against the epoch.
4. **Given** `batches_per_epoch: null`, **When** an epoch runs, **Then** it has as many batches as one full pass over the training pictures (pictures ÷ (P × K), rounded down).

### User Story 2 - The model can learn one batch by heart (Priority: P1)

**Acceptance Scenarios**:

1. **Given** one fixed fake batch and a tiny model, **When** it trains on that batch only, **Then** the loss falls below 10% of its first value within 200 steps.

### User Story 3 - Random triplets and the standard augmentation (Priority: P1)

**Acceptance Scenarios**:

1. **Given** a batch with labels, **When** random triplets are drawn with a fixed seed, **Then** every positive has the anchor's label and is not the anchor, every negative has a different label, and the same seed gives the same triplets.
2. **Given** `training.augment: standard`, **When** a training picture is made, **Then** the transform is exactly the docs' standard one.

### Edge Cases

- The "not sure" threshold and the memory galleries are made only with the `gallery` protocol (the default for session data, so today's behaviour is kept). With `leave_one_out` (the default for SOP) they are skipped, and the log says so.
- `patience: null` turns early stopping off.
- An item with a single picture in a batch has no positive: it is skipped by the random miner. P × K sampling with K ≥ 2 makes this rare.

## Requirements *(mandatory)*

### Requirements covered

| Requirement | Defined in | Shown to be met by |
|---|---|---|
| `train-ladder` (rung 0) | [docs/requirements.md §13](../../docs/requirements.md#13-training-and-evaluation) | User Story 1; `configs/rung0.yaml` |
| `train-tune-on-validation` | [docs/requirements.md §13](../../docs/requirements.md#13-training-and-evaluation) | Early stopping and the checkpoint use validation only; the test split is never opened (test) |
| `repeat-run-records` | [docs/requirements.md §13](../../docs/requirements.md#13-training-and-evaluation) | Run record as in task 101, for split-file data too |

**Decisions relied on**: Decision 11 (long runs in notebooks; the config runs unchanged there).

**Build-order step**: Phase 1.4 (task 103). The real run waits for the SOP split files (task 201) and GPU time.

### Functional Requirements

- **FR-001**: The fine-tuning runner reads either data layout through `list_split`, and scores validation with the configured `eval_protocol` (gallery or leave-one-out), every epoch.
- **FR-002**: `training.miner: random` is built (random triplets inside the P × K batch, seeded by the training seed). `batch_hard` stays.
- **FR-003**: `training.augment: standard` (the only value for now; `head_camera` arrives with rung 7, task 109). The standard transform is the docs' one; the fake and prototype configs switch to it.
- **FR-004**: `training.patience`: an integer ≥ 1 or null.
- **FR-005**: `training.batches_per_epoch`: an integer or null (a full pass).
- **FR-006**: `curves.png` (loss and validation Recall@1 per epoch) next to `log.csv`.
- **FR-007**: `configs/rung0.yaml` (SOP, `resnet18`, `pretrained: false`, `unfreeze_blocks: all`, triplet margin 0.2, `miner: random`, P × K = 32 × 4, a full pass per epoch, up to 20 epochs, patience 3, AdamW with weight decay 0.05, learning rate 1e-3 for both head and backbone, seed 0) and `configs/fake_rung0.yaml`.

### Gaps found

- The docs give learning rates for the pretrained rungs (head 1e-3, backbone 1e-5). A randomly initialised ResNet-18 cannot learn at 1e-5, so rung 0 uses 1e-3 for the whole model. This is recorded in the config's comment and in the report later; rung 4's settings search may revisit it.

## Success Criteria *(mandatory)*

- **SC-001**: The one-batch test passes on CPU in under 20 seconds.
- **SC-002**: Rung 0's fake twin runs end to end on both layouts in tests, and early stopping is proven on a scripted score sequence.
- **SC-003**: `make smoke` stays under 5 minutes.

## Assumptions

- The cosine schedule and warm-up are task 104 (rung 3); rung 0 uses a constant learning rate.
- Prototype extras that only make sense for known items (the threshold and the memory galleries) keep working on session data.
