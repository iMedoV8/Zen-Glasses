# Feature Specification: Rung 4, batch-hard mining

**Feature Branch**: `task/105-rung4-hard-mining` · **Feature folder**: `specs/105-rung4-hard-mining` · **Created**: 2026-11-28 · **Status**: Draft

**Input**: Phase 1.5, task 105: "Rung 4 (`train-ladder`): rung 3 plus batch-hard mining for the triplet loss; config `configs/rung4.yaml`. A test on a tiny hand-made batch checks that the miner picks the hardest positive and the hardest negative."

## In short

Rung 4 is rung 3 with one change: instead of random triplets, each picture is trained against its *hardest* partner pictures in the batch (the farthest picture of the same item, and the closest picture of a different item). The loss already exists from the prototype. This task makes the choice of pictures visible and tested, and adds the rung 4 config. Done means a test on a hand-made batch proves the picks, and `configs/rung4.yaml` differs from `configs/rung3.yaml` only in the miner.

**Words used here**:
- **Hardest positive**: of the pictures with the same label as the anchor (not the anchor itself), the one farthest from it.
- **Hardest negative**: of the pictures with a different label, the one closest to the anchor.

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Proven batch-hard picks (Priority: P1)

**Acceptance Scenarios**:

1. **Given** a hand-made batch where distances are known, **When** the miner runs, **Then** for every anchor it returns the index of the farthest same-label picture and the closest different-label picture.
2. **Given** an anchor whose label appears once in the batch, **When** the miner runs, **Then** that anchor is skipped (no positive), and the loss is the mean over the anchors that have both.
3. **Given** the existing `batch_hard_triplet_loss`, **When** it is rewritten to use the miner, **Then** it gives the same values as before on the existing tests.

### User Story 2 - Rung 4 config (Priority: P1)

**Acceptance Scenarios**:

1. **Given** `configs/rung4.yaml` and `configs/rung3.yaml`, **When** they are compared, **Then** they differ only in `rung` and `training.miner` (`batch_hard` vs `random`) and the run name. That is what makes the comparison fair (RULES.md §3).

### Edge Cases

- A batch where every picture has the same label has no negatives: the loss is 0 and no error is raised.

## Requirements *(mandatory)*

| Requirement | Defined in | Shown to be met by |
|---|---|---|
| `train-ladder` (rung 4) | [docs/requirements.md §13](../../docs/requirements.md#13-training-and-evaluation) | User Stories 1–2 |

**Build-order step**: Phase 1.5 (task 105). Its search, folds and seeds come with task 106.

- **FR-001**: `models/losses.py` gains `hardest_pairs(emb, labels) -> (anchor_idx, pos_idx, neg_idx)` for anchors that have both. `batch_hard_triplet_loss` uses it, with the same results on existing tests.
- **FR-002**: `configs/rung4.yaml` = `configs/rung3.yaml` with `rung: 4`, `miner: batch_hard` and its own `run_name`. A test checks that the two configs differ in only those keys. `configs/fake_rung4.yaml` likewise from `fake_rung3.yaml`.

### Gaps found

None.

## Success Criteria *(mandatory)*

- **SC-001**: The hand-made batch test passes, and the existing triplet-loss tests pass unchanged.
