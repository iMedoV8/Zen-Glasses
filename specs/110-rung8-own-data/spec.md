# Feature Specification: Rung 8, stage 2 on our own items

**Feature Branch**: `task/110-rung8-own-data` · **Feature folder**: `specs/110-rung8-own-data` · **Created**: 2026-11-28 · **Status**: Draft

**Input**: Phase 1.9, task 110: "Rung 8 (`train-ladder`): start from the best rung 7 checkpoint and fine-tune on Zen Lookalikes sessions s1–s2 with a lower learning rate; choose settings with leave-one-session-out over s1, s2 and s3; session s4 is never read. Report SOP validation before and after, to show any forgetting. Config `configs/rung8.yaml`."

## In short

Rung 8 adapts the SOP-trained model to the wearer's own lookalike items: a second, short training on our recordings (sessions s1 and s2), starting from rung 7's best checkpoint, with a lower learning rate. Settings are chosen by training on two of s1, s2, s3 and validating on the third, three times. Session s4 is never read. SOP validation is scored before and after, to show whether the model forgot SOP. Done means the runner can start from a checkpoint, the search has a leave-one-session-out mode, and `configs/rung8.yaml` is ready for when the data worker's crops exist.

**Words used here**: *stage 2*, *forgetting*, *leave-one-session-out* (Phase 1.9).

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Start from a checkpoint (Priority: P1)

**Acceptance Scenarios**:

1. **Given** `init_from: <run folder or best.pt>`, **When** training starts, **Then** the model is built from that checkpoint's settings and weights (backbone, head, LoRA if any), and epoch 0's scores equal the checkpoint's scores on the same data.
2. **Given** `init_from` whose backbone or head size differs from the config, **When** training starts, **Then** it refuses with a plain message naming the mismatch.
3. **Given** a finished run, **When** the run record is read, **Then** it names the `init_from` checkpoint and its sha256.

### User Story 2 - Forgetting check (Priority: P1)

**Acceptance Scenarios**:

1. **Given** `extra_val` = SOP validation (task 109's extra validation set), **When** rung 8 trains, **Then** `log.csv` shows SOP validation Recall@1 at epoch 0 (before) and every epoch after, and `scores.json` holds `extra_val_before` and `extra_val_after` (at the best epoch).

### User Story 3 - Leave-one-session-out search mode (Priority: P1)

**Acceptance Scenarios**:

1. **Given** `--mode loso` and `loso_sessions: [s1, s2, s3]`, **When** it runs, **Then** it trains three times (each time on two sessions, validating on the third), and writes the three scores, mean and spread to `loso.json`.
2. **Given** any rung 8 mode, **When** it runs, **Then** no picture of s4 (the test session) is opened (tested), and a config listing s4 in `loso_sessions` or in train/val is refused.

### Edge Cases

- Session-layout data without an `objects` list: every item folder is an item, so rung 8 does not need our item list typed into the config. With an `objects` list, only those items are used (today's behaviour).

## Requirements *(mandatory)*

| Requirement | Defined in | Shown to be met by |
|---|---|---|
| `train-ladder` (rung 8) | [docs/requirements.md §13](../../docs/requirements.md#13-training-and-evaluation) | User Stories 1–3 |
| `train-tune-on-validation` | [docs/requirements.md §13](../../docs/requirements.md#13-training-and-evaluation) | s4 never opened (test) |

**Build-order step**: Phase 1.9 (task 110). The real run needs the data worker's cleaned crops (Phase 2.4) and the rung 7 checkpoint.

- **FR-001**: Optional `init_from` (a path to a run folder or a `best.pt`), loaded with `load_trained`'s rules (`weights_only=True`).
- **FR-002**: `--mode loso` in `zen_glasses.train.search`, with `search.loso_sessions`.
- **FR-003**: `objects` optional for session layout (all item folders).
- **FR-004**: `configs/rung8.yaml`: `data_dir: datasets/zen_lookalikes`, sessions train `[s1, s2]`, val `[s3]`, test `[s4]`, `init_from: runs/rung7/best.pt`, learning rates ten times lower than rung 7's (head 1e-4, backbone 1e-6), fewer epochs (10, patience 3), `extra_val` = SOP validation, `search.loso_sessions: [s1, s2, s3]`. `configs/fake_rung8.yaml` starts from a fake run made in tests.

### Gaps found

- "Lower learning rate" has no number in the docs; ten times lower than rung 7's is used and written in the config comment.

## Success Criteria *(mandatory)*

- **SC-001**: A fake checkpoint loaded with `init_from` reproduces its validation score at epoch 0.
- **SC-002**: The LOSO mode runs three folds on fake data in tests; s4 is never opened.
