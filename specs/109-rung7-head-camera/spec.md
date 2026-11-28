# Feature Specification: Rung 7, head-camera augmentation

**Feature Branch**: `task/109-rung7-head-camera` · **Feature folder**: `specs/109-rung7-head-camera` · **Created**: 2026-11-28 · **Status**: Draft

**Input**: Phase 1.8, task 109: "Rung 7 (`train-ladder`): the best rung 6 setup plus head-camera augmentation exactly as in `docs/training-and-data.md` §2.4 (motion blur, low light, tilt, random resized crop, JPEG compression, noise). Config `configs/rung7.yaml`. Save a grid picture of augmented examples (objects only) for the report. Choose settings on validation only: SOP validation and our session s3. The headset clips are test-only and are not read."

## In short

Headset footage is blurry, dark, tilted and compressed, unlike SOP's clean product photos. Rung 7 trains with pictures changed in exactly those ways, to shrink that gap. This task adds the head-camera augmentation with the ranges from the docs, and a second validation set (our session s3) that is scored next to SOP validation. It also adds a command that saves a grid of augmented examples for the report. Done means `configs/rung7.yaml` is ready, its fake twin trains in tests, and the grid command works on object crops.

**Words used here**: *augmentation*, *domain gap* (Phase 1.8). Also:
- **Extra validation set**: a second validation split scored every epoch (here our session s3), reported next to the main one.

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Head-camera augmentation (Priority: P1)

**Acceptance Scenarios**:

1. **Given** `training.augment: head_camera`, **When** a training picture is made, **Then** it goes through: random resized crop (scale 0.4–1.0, aspect 0.75–1.33), horizontal flip, motion blur (kernel 3–15 px, random angle), gamma 1.2–2.5 and brightness down to −40% (low light), rotation ±25°, JPEG quality 40–90, and Gaussian noise σ 0–0.05. Each change has the docs' range and its own probability from the config.
2. **Given** a fixed seed, **When** the same picture is augmented twice, **Then** the results are identical.
3. **Given** the ranges in `training.augment_params`, **When** they are read, **Then** the defaults equal §2.4, and any changed range is recorded in the run record.

### User Story 2 - A second validation set (Priority: P1)

**Acceptance Scenarios**:

1. **Given** `extra_val: {name, data_dir, split, eval_protocol}`, **When** training runs, **Then** each epoch also scores that set, and `log.csv` has a column for it.
2. **Given** `selection: val` (default) or `selection: mean`, **When** the best epoch is chosen (checkpoint, early stopping, search objective), **Then** it uses the main validation Recall@1, or the mean of the main and extra validation Recall@1.

### User Story 3 - The augmentation grid (Priority: P2)

**Acceptance Scenarios**:

1. **Given** a folder or a split of object crops, **When** `python -m zen_glasses.train.augment_grid --config C --image <crop> --out results/augmentation_grid.png` runs, **Then** it writes a 4 × 4 grid of 16 augmented versions of that crop, seeded.

### Edge Cases

- The grid command refuses an `--image` path outside the config's `data_dir` (it is meant for object crops of our dataset; RULES.md: no faces).
- `extra_val` pointing at a test split (for example s4 or `test.txt`): refused (`train-tune-on-validation`).

## Requirements *(mandatory)*

| Requirement | Defined in | Shown to be met by |
|---|---|---|
| `train-ladder` (rung 7) | [docs/requirements.md §13](../../docs/requirements.md#13-training-and-evaluation) | User Stories 1–3 |
| `train-tune-on-validation` | [docs/requirements.md §13](../../docs/requirements.md#13-training-and-evaluation) | `extra_val` refuses test splits; headset clips are never read |

**Build-order step**: Phase 1.8 (task 109). The real run also needs the Zen Lookalikes crops (data worker, Phase 2.4) for s3.

- **FR-001**: `training.augment: head_camera` built (the "not built yet (task 109)" refusal goes away), with optional `training.augment_params` (ranges and probabilities; defaults = §2.4).
- **FR-002**: Optional `extra_val` and `selection` keys.
- **FR-003**: `zen_glasses.train.augment_grid` command.
- **FR-004**: `configs/rung7.yaml` = `configs/rung4.yaml`'s setup (until the rung 6 winner is known; a top comment says the style block follows the rung 6 winner) with `augment: head_camera`, `extra_val` = Zen Lookalikes s3 (`data_dir: datasets/zen_lookalikes`, session `s3`, gallery protocol), `selection: mean`. Plus `configs/fake_rung7.yaml`.

### Gaps found

- "The best rung 6 setup" is not known before real runs. As in rung 6, the config starts from the rung 4 setup and says so.
- "Choose settings on SOP validation and s3" does not say how to combine the two. This task uses the mean of the two Recall@1 values (`selection: mean`) and records it; the team lead may change it in the config.

## Success Criteria *(mandatory)*

- **SC-001**: The augmentation is seeded and in range (tests on random pictures and on the parameters actually drawn).
- **SC-002**: A fake rung 7 run with an extra validation set trains end to end; the selection rule is tested.
- **SC-003**: The grid command writes a 4 × 4 PNG in tests (to `tmp_path`).
