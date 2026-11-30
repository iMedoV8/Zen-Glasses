# Implementation Plan: Seed runs the evaluation tools accept

**Branch**: `task/118-seed-run-records` | **Date**: 2026-11-30 | **Spec**: [spec.md](spec.md)

## In short

```text
before: seeds → picture lists → record: hash of the lists       → evaluation: hash of the file → refused
after:  seeds → the config's splits, record_test=False → record: hashes of the train and val files → accepted
```

## Decisions

- **Fix the record, not the evaluation check.** That check catches changed split files, so it stays as strict as it is.
- **The data and the training do not change.** Both ways read the same train and validation splits, in the same order. Only the record and the folder name differ.
- **The run name is part of each folder's name,** because evaluation identifies a run by rung, test set and folder name. With the old names, different rung 5 losses or rung 6 variants would all be called `seed_0`.

## Constitution Check

- Tests first, with fake data on the CPU and no network. No new dependency.
- Privacy: none (no personal data or network). Experiments: "repeatable runs" and "the test set is used once" (seed runs no longer need it for their record). Speed: none.
