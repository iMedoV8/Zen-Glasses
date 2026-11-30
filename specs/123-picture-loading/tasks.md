# Tasks: Load pictures faster without changing training

- [x] T001 Tests, shown failing first: identical batches and random-number state, other edits unchanged, loading ahead, errors, no hidden random numbers and identical validation fingerprints (scenarios 1 to 6).
- [x] T002 `train/loading.py`, used by `train/runner.py`, and threads for `embed_images` in `common.py`.
- [x] T003 Compare the 13 fake training set-ups before and after (SC-002), and time real training pictures (SC-003).
- [x] T004 Add the first paid test's results, including the set-up that ran out of memory, to task 119's research notes.
- [x] T005 Gate: `make check`, `make smoke`, `make security`.
