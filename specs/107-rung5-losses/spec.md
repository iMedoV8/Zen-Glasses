# Feature Specification: Rung 5, comparing five losses

**Feature Branch**: `task/107-rung5-losses` · **Feature folder**: `specs/107-rung5-losses` · **Created**: 2026-11-28 · **Status**: Draft

**Input**: Phase 1.6, task 107: "Rung 5 (`train-ladder`): compare contrastive, triplet, multi-similarity, ArcFace and SupCon on the rung 4 setup, using `pytorch-metric-learning` (check its licence) and keeping the prototype's own triplet loss as a cross-check test. One config per loss in `configs/rung5/`, each with its search space from `docs/training-and-data.md` §2.3. Every loss gets the same search budget. Save results for all five, not only the winner."

## In short

Rung 5 asks which training objective fits our task best. The rung 4 setup stays fixed, and only the loss changes, among five well-known ones. The library `pytorch-metric-learning` provides four of them. Our own batch-hard triplet loss stays, and a test proves the library's triplet loss gives the same number. Done means five configs that differ only in their loss, with equal search budgets, that all train end to end in tests.

**Words used here**: see Phase 1.6 in the implementation plan (contrastive, triplet, multi-similarity, ArcFace, SupCon). Also:
- **Class centres** (ArcFace): one learned vector per training product. They are trained too, with their own learning rate.
- **Two views** (SupCon): each picture appears twice in the batch, with two different augmentations, and both copies share its label.

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Train with any of the five losses (Priority: P1)

**Acceptance Scenarios**:

1. **Given** `training.loss` set to any of `contrastive`, `triplet`, `multi_similarity`, `arcface`, `supcon` with its `loss_params`, **When** training runs (fake data, stand-in), **Then** it trains and writes the usual outputs, and the loss falls on a one-batch check for each of the five.
2. **Given** `arcface`, **When** the optimiser is built, **Then** the class centres are trained with `lr.loss`, and the number of classes equals the number of training products.
3. **Given** `supcon`, **When** a batch is built, **Then** it holds two differently augmented views of each picture with the same label.
4. **Given** `multi_similarity`, **When** a batch is scored, **Then** the library's multi-similarity miner chooses the pairs. Given `triplet`, our own batch-hard (or random) triplet loss is used, as in rung 4.

### User Story 2 - The cross-check and fair configs (Priority: P1)

**Acceptance Scenarios**:

1. **Given** a batch, **When** our `batch_hard_triplet_loss` and the library's triplet loss (with its batch-hard miner, the same distance and a plain mean) score it, **Then** the two numbers match within 1e-5.
2. **Given** the five configs in `configs/rung5/`, **When** they are compared, **Then** they differ only in `run_name`, `training.loss`, `training.loss_params`, `training.miner`, `training.lr.loss` (ArcFace only) and the loss-specific entries of `search.space`. `search.trials`, `epochs`, `subset` and `seed` are identical (the same budget).

### Edge Cases

- `arcface` without `lr.loss`, or `loss_params` with unknown keys: refused by the config check.
- `supcon` doubles the pictures per batch. P × K stays as configured, so each step sees 2 × P × K views; this is recorded in the run log.

## Requirements *(mandatory)*

| Requirement | Defined in | Shown to be met by |
|---|---|---|
| `train-ladder` (rung 5) | [docs/requirements.md §13](../../docs/requirements.md#13-training-and-evaluation) | User Stories 1–2 |

**Build-order step**: Phase 1.6 (task 107).

- **FR-001**: New dependency `pytorch-metric-learning` (MIT licence), added by the orchestrator.
- **FR-002**: `training.loss` accepts the five names; `training.loss_params` per loss: contrastive `{pos_margin, neg_margin}`; triplet `{margin}` (`training.margin` stays accepted for rungs 0–4); multi_similarity `{alpha, beta, base, epsilon}`; arcface `{margin, scale}` (margin written in **degrees** in the config, converted to radians in `make_loss`, because pytorch-metric-learning 3.0.4 takes radians); supcon `{temperature}`.
- **FR-003**: A `models/losses.py` factory `make_loss(cfg, num_classes, embed_dim) -> LossBundle` (the loss callable, any trainable loss parameters, and whether two views are needed).
- **FR-004**: `configs/rung5/{contrastive,triplet,multi_similarity,arcface,supcon}.yaml`, each the rung 4 config plus its loss and the search space of training-and-data.md §2.3 (the shared rung 4 search space plus the loss's own settings), with identical budgets.
- **FR-005**: The winner is chosen later from real runs. Every loss's search output is kept (task 106's `trials.csv` per config).

### Gaps found

- ArcFace's margin: the docs name "margin m" without a unit. The installed library (3.0.4) takes radians. The config uses degrees (easier to read; default 28.6° ≈ 0.5 rad), and `make_loss` converts. A test checks the conversion.

## Success Criteria *(mandatory)*

- **SC-001**: All five losses pass a one-batch check and a short end-to-end fake run in tests, offline, in under 1 minute in total.
- **SC-002**: The triplet cross-check passes.
