---

description: "Task list for task 110: rung 8, stage 2 on our own items"
---

# Tasks: Rung 8, stage 2 on our own items

**Input**: [plan.md](plan.md) (design decisions 1–4), [spec.md](spec.md)

**Tests**: MANDATORY and first; each is seen to FAIL before its code. Existing test functions are not edited. New keys are optional.

- [x] T001 New config-check functions in `tests/unit/test_config_check.py` (plan "Test levels").
- [x] T002 [P] `tests/pipeline/test_rung8_fake.py`.
- [x] T003 [P] `tests/pipeline/test_loso_mode.py`.

Run them; see them FAIL.

- [x] T004 `init_from` and before/after scores in `train/runner.py` (decisions 1–2).
- [x] T005 LOSO mode in `train/search.py` (decision 3).
- [x] T006 Optional `objects` (decision 4), including the video indexer's refusal.
- [x] T007 [P] `configs/rung8.yaml`, `configs/fake_rung8.yaml` (spec FR-004).
- [x] T008 `docs/README.md`: rung 8 and the LOSO command. Run `make format`, `make check`, `make smoke` (wall time), `make security`. Report exact results. Do not commit.
