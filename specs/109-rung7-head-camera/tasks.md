---

description: "Task list for task 109: rung 7, head-camera augmentation"
---

# Tasks: Rung 7, head-camera augmentation

**Input**: [plan.md](plan.md) (design decisions 1–5), [spec.md](spec.md)

**Tests**: MANDATORY and first; each is seen to FAIL before its code. Existing test functions are not edited, except the one allowed row change in plan "Test levels". New keys are optional.

## Phase 1: Tests first

- [x] T001 [P] `tests/unit/test_head_camera.py`.
- [x] T002 New config-check functions (and the one allowed row change).
- [x] T003 [P] `tests/pipeline/test_rung7_fake.py`.
- [x] T004 [P] `tests/pipeline/test_augment_grid.py`.

Run them; see them FAIL.

## Phase 2: Code

- [x] T005 `train/augment.py` and the `train_transform` dispatch (decisions 1–2).
- [x] T006 `train/runner.py`: `extra_val`, `selection` (decision 3); `common.py` config check.
- [x] T007 `train/augment_grid.py` (decision 4).
- [x] T008 [P] `configs/rung7.yaml`, `configs/fake_rung7.yaml` (decision 5).

## Phase 3: Polish

- [x] T009 `docs/README.md`: rung 7 and the grid command. Run `make format`, `make check`, `make smoke` (wall time), `make security`; by hand, `make smoke` then `train --config configs/fake_rung7.yaml` and the grid command on one fake crop to the system temp dir (not `results/`). Report exact results. Do not commit.
