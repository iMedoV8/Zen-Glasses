# Feature Specification: Load pictures faster without changing training

**Feature Branch**: `task/123-picture-loading` · **Feature folder**: `specs/123-picture-loading` · **Created**: 2026-12-01 · **Status**: Draft

**Input**: The first paid test (task 119, 2026-12-01, `ml.g6.2xlarge`) showed that loading pictures took 51% to 70% of each batch's time. On 2026-12-01 the team lead approved fixing it before any AWS training. [Task 119](../119-sagemaker-training/spec.md) says that a fix must keep the same pictures, order and random edits, shown by a test.

## In short

Pictures were opened and edited one at a time while the GPU waited. Now several threads open and edit them, and the next batch loads while the GPU trains on the current one. **Only choosing the random edits uses random numbers, so that still happens one at a time, in the same order.** Training gets exactly the same numbers as before.

## User Scenarios & Testing *(mandatory)*

1. **Same batches.** Given the same seed, the new loading gives exactly the same tensors as the old loading, bit for bit, and leaves the random-number generators in the same state. This is true for one and two views, and for pictures of different sizes, shapes and colour modes.
2. **Other edits.** Edits that are not the standard ones (rung 7's head-camera edits) still run one picture at a time, with the old code.
3. **Load ahead.** While one batch trains, at most the next one loads. Batches keep their order. At the end of an epoch, no extra random numbers are used.
4. **Errors.** If a training step fails or is interrupted, training waits for the batch that is loading before it passes the error on. Otherwise, that batch could use random numbers after the next search trial has set its seed. A loading error reaches training as before.
5. **No hidden random numbers.** A test checks that a training step does not use the shared CPU random numbers, for every loss and fine-tuning style of rungs 5 and 6. Loading ahead is only safe while this is true.
6. **Validation.** Validation pictures are opened and prepared by several threads. They have no random edits, and the fingerprints are exactly the same.

## Requirements *(mandatory)*

| Requirement | Defined in | Shown to be met by |
|---|---|---|
| `repeat-run-records` | [docs/requirements.md §13](../../docs/requirements.md#13-training-and-evaluation) | Scenarios 1 to 5 |
| `train-ladder` (fair comparisons between rungs) | same | Scenarios 1, 2 and 6 |

- **FR-001**: The new loading code is in `train/loading.py`. It uses at most 8 threads. It adds no setting and no dependency.
- **FR-002**: Random edits are chosen by torchvision's own `get_params` functions, in today's order.
- **FR-003**: Only the main thread moves pictures to the GPU.

## Success Criteria *(mandatory)*

- **SC-001**: Tests for scenarios 1 to 6 fail or show missing code before the change, except those that check what must not change. No existing test changes.
- **SC-002**: The 13 fake training set-ups compared in task 119 give identical weights, logs (without times), scores, printed lines, run records (without commit and times) and random-number states before and after.
- **SC-003**: On real training pictures, the new loading is faster on the team lead's laptop and gives identical batches. **Only another approved paid test can show the gain on AWS.**
- **SC-004**: `make check`, `make smoke` and `make security` pass.

## Out of scope

Changing any edit, picture size or batch size; loading with several processes; preparing pictures on the GPU; the set-up that ran out of memory; another upload or paid test.
