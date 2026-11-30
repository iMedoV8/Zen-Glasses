# Implementation Plan: The tuned rung 4 config

**Branch**: `task/117-rung4-tuned-config` | **Date**: 2026-11-30 | **Spec**: [spec.md](spec.md)

## In short

One new config, one new test and one note in the documents. No code changes.

## Decisions

- **A new file,** because an existing test compares `rung3.yaml` with `rung4.yaml`, and the default settings must stay available.
- **A new run name,** so its results go to `runs/rung4_tuned-folds` and `runs/rung4_tuned-seeds`, and can never overwrite runs made with the default settings.
- **The values come from the review message** about the Legion's search. The original `best_config.yaml` stays out of git because it contains a personal path. Before the folds, the Legion compares the two files: only `data_dir` and `run_name` may differ.

## Constitution Check

- Tests first. No new dependency. Privacy: "nothing personal in git" (`data_dir` is `datasets/sop`, not a personal path).
- Experiments: "repeatable runs", "fair comparisons" and "report everything". The settings were chosen using validation only. The test split is not used. Speed: none.
