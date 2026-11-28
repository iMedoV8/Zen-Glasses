---

description: "Task list for task 111: the threshold and the finished model package"
---

# Tasks: The threshold and the finished model package

**Input**: [plan.md](plan.md) (design decisions 1–5), [spec.md](spec.md)

**Tests**: MANDATORY and first; each is seen to FAIL before its code. Existing test functions are not edited; task 102's package tests must keep passing.

- [x] T001 [P] `tests/unit/test_pick_threshold.py` (decision 1).
- [x] T002 [P] `tests/pipeline/test_zen_ft_export.py` (plan "Test levels", including `test_export_name_is_not_a_path`).

Run them; see them FAIL.

- [x] T003 `evaluate/threshold.py` (decision 1).
- [x] T004 Per-query best score and correctness from the shared validation scorer (decision 2).
- [x] T005 `export_trained`, `--name`, `--baseline` (decision 3); `export_frozen` uses `pick_threshold` (decision 5).
- [x] T006 `models/package.py` loads both kinds and the legacy frozen form (decision 4).
- [x] T007 `docs/README.md`: how to export `zen-ft`. Run `make format`, `make check`, `make smoke` (wall time), `make security`; by hand, a fake run exported as `zen-ft` to the system temp dir and loaded back. Report exact results. Do not commit.
