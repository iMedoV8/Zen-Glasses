# Tasks: Run record fixes from the rung 3 review

- [x] T001 Test: committed `splits/**/*.txt` and `results/*.csv` contain no CR byte (`tests/test_repo_hygiene.py`).
- [x] T002 `.gitattributes`: `splits/** text eol=lf`, `results/*.csv text eol=lf`.
- [x] T003 Test: a fake CPU training run with `mixed_precision: bf16` writes `precision_used: "float32"`; one with native bf16 mocked writes `"bf16"`.
- [x] T004 `src/zen_glasses/train/runner.py`: write `precision_used` to `metadata.json`.
- [x] T005 `src/zen_glasses/data/splits.py`: missing-picture error names the line as written.
- [x] T006 README: the bf16 sentence names `precision_used`.
- [x] T007 465 → 419 in the plan, `docs/quick-tests/training-time.md` (recompute minutes and hours) and `notebooks/timing.ipynb`.
- [x] T008 DINOv3-small in Phase 1.4 and forward-looking plan text; note in `specs/104-rung3-fine-tune/spec.md`.
- [x] T009 Gate: `make check`, `make smoke`, `make security`.
