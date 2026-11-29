# Tasks: Trial kits

Tests come before the code they check; each is shown failing first.

- [x] T001 Hygiene test: `trials/ask.csv` must be ignored; add `/trials/` to `.gitignore`.
- [x] T002 Tests, then `configs/trials.yaml` and reading it: every trial and number in FR-001, and bad settings refused by name.
- [x] T003 Tests, then `new`: one row per planned try, existing sheets never changed (including links), two runs at once.
- [x] T004 Tests, then reading sheets: commas, semicolons with decimal commas, byte-order mark, Windows line endings; each mistake in scenario 4 names the place without repeating the typed text; missing, repeated, added and moved rows.
- [x] T005 Hand-worked tests, then scoring: shares with Wilson intervals, incomplete sheets, judges, checks that must be 0, medians, nothing filled in, `person_reminder` with its 20/10 split.
- [x] T006 Tests, then saving: all sheets checked before anything is saved, the summary replaced in one step, a sheet that has gone missing, no typed text in the summary or output.
- [x] T007 Documents: `docs/README.md` (the commands, codes instead of names, where to keep sheets, what the interval does not cover) and Phase 2.6 of the plan (folder and command only; keep its learning material).
- [x] T008 Gate: `make check`, `make smoke`, `make security`.
