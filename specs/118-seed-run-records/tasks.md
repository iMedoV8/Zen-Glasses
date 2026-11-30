# Tasks: Seed runs the evaluation tools accept

- [x] T001 Test, shown failing first: three seed runs are evaluated without the test split being opened, record the split files' hashes and have their own names (scenarios 1 to 3).
- [x] T002 `record_test` in `train/runner.py` and `train/records.py`, used by `train/search.py`; new seed folder names. Existing tests still pass unchanged (scenario 4).
- [x] T003 Gate: `make check`, `make smoke`, `make security`.
