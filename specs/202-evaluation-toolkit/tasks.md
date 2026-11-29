# Tasks: The evaluation toolkit

Tests come before the code they check; each is shown failing first.

- [x] T001 Hand-worked tests, then `evaluate/retrieval.py`: Recall@1/5, MAP@R, single-picture products, ties, gallery protocol, missing item, lookalike groups; scores in blocks match scores in one go and the existing Recall@K (FR-001, FR-002).
- [x] T002 Hand-worked tests, then `evaluate/intervals.py`: products and pictures differ when pictures of a product are alike, unequal product sizes, the same draw for both models, fixed seed, fewer than 2 products, Wilson (38 of 40) (FR-003).
- [x] T003 Tests, then `evaluate/runs.py`: each method rebuilt, run files unchanged, split hash mismatch refused, a validation score that cannot be reproduced refused before anything is written (FR-004).
- [x] T004 Tests, then the test-set guard: every refusal happens before any test list or picture is opened; the record is on disk before the first one; a crash after the record still counts; settings, seeds and rungs 5–6; two processes at once (FR-006, scenario 3).
- [x] T005 Tests, then the summary and `--against`: columns, replacing validation rows, never replacing test rows, different pictures refused, the three verdicts, fake runs kept out of `results/` (FR-005, scenario 2).
- [x] T006 Tests, then the command line: `--run` and `--config`, and `--config` cannot reach the test split (scenario 5). `make smoke` runs the toolkit on the fake run and saves outside `results/`.
- [x] T007 Documents: `training-and-data.md` §8 (both intervals), `system.md` §3.5 and the plan's hand-over table (new columns), the plan's Phase 2.3 text, and `docs/README.md` (the commands and the final-score steps).
- [x] T008 Gate: `make check`, `make smoke`, `make security`.
