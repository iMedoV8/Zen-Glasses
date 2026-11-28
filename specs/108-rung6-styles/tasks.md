---

description: "Task list for task 108: rung 6, how much to fine-tune"
---

# Tasks: Rung 6, how much to fine-tune

**Input**: [plan.md](plan.md) (design decisions 1–4), [spec.md](spec.md)

**Tests**: MANDATORY and first; each is seen to FAIL before its code. Existing test functions are not edited; new functions may be added to `tests/unit/test_config_check.py`. New config keys are optional, so inline test configs keep working.

## Phase 1: Tests first

- [x] T001 [P] `tests/unit/test_lora.py` (plan decision 1; spec US1).
- [x] T002 [P] `tests/unit/test_llrd.py` (decision 2; spec US2).
- [x] T003 [P] `tests/unit/test_rung6_configs.py` (decision 4; spec US3 scenario 1).
- [x] T004 New config-check functions: `model.lora` (`rank` int ≥ 1, `alpha` > 0, needs `unfreeze_blocks: 0`, refused with `resnet18`); `training.llrd` (null or 0.5–1.0).
- [x] T005 `tests/pipeline/test_rung6_fake.py` (plan "Test levels"): includes saving and reloading a LoRA checkpoint with `load_trained`, giving identical fingerprints.

Run them; see them FAIL.

## Phase 2: Code

- [x] T006 `models/lora.py` (decision 1).
- [x] T007 `train/param_groups.py` (decision 2).
- [x] T008 `train/runner.py`, `models/embedding.py` (decision 3; the checkpoint records `lora` so `load_trained` rebuilds it), `common.py` (config check).
- [x] T009 [P] The 10 configs (decision 4).

## Phase 3: Polish

- [x] T010 `docs/README.md`: one line for rung 6. Run `make format`, `make check`, `make smoke` (wall time), `make security`; by hand, a short fake LoRA run. Report exact results. Do not commit.
