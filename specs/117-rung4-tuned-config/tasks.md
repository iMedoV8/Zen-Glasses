# Tasks: The tuned rung 4 config

- [x] T001 Test, shown failing first: the tuned config differs from `rung4.yaml` only in the three allowed values, matches trial 11 exactly and loads (scenarios 1 and 2).
- [x] T002 Add `configs/rung4_tuned.yaml`.
- [x] T003 Note in `docs/training-and-data.md` §3 how to report rung 4's bf16 loss.
- [x] T004 Gate: `make check`, `make smoke`, `make security`.
