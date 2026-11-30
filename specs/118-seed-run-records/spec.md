# Feature Specification: Seed runs the evaluation tools accept

**Feature Branch**: `task/118-seed-run-records` · **Feature folder**: `specs/118-seed-run-records` · **Created**: 2026-11-30 · **Status**: Draft

**Input**: The review of the rung 4 settings search (2026-11-30) found that the evaluation tools (task 202) refuse every run made with `--mode seeds` (task 106): "val split sha256 differs from the run record." The team lead asked for this fix on 2026-11-30.

## In short

A seed run trains on the config's own train and validation splits, but recorded a hash of its picture lists. Evaluation compares that record with the hash of the split file, so the two never match when the splits are files. Seed runs now record the split files' hashes. They do not open the test split, and each has its own folder name.

## User Scenarios & Testing *(mandatory)*

1. **Evaluate.** Given the three runs from `--mode seeds` with split files, when the evaluation tools load one and score validation again, then it is accepted and its saved score is reproduced.
2. **Test split.** When `--mode seeds` trains, and when the evaluation tools score one of its runs on validation, then the test split file and test pictures are never opened. A seed run's record has no `test` entry.
3. **Names.** Given a config named `rung4_tuned`, when its seed runs are saved, then their folders are `runs/rung4_tuned-seeds/rung4_tuned-seed0`, `-seed1` and `-seed2`. Evaluation uses the folder's name, so results from different configs do not get the same name.
4. **Nothing else changes.** Search, fold and leave-one-session-out runs still record the hash of the picture lists they were given. Normal training still records all its splits, including the test split's hash.

## Requirements *(mandatory)*

| Requirement | Defined in | Shown to be met by |
|---|---|---|
| `repeat-run-records` | [docs/requirements.md §13](../../docs/requirements.md#13-training-and-evaluation) | Scenarios 1, 3 and 4 |
| `train-evaluate` (validation) | [docs/requirements.md §13](../../docs/requirements.md#13-training-and-evaluation) | Scenario 1 |
| `train-tune-on-validation` | [docs/requirements.md §13](../../docs/requirements.md#13-training-and-evaluation) | Scenario 2 |

- **FR-001**: In `--mode seeds`, `train` reads the config's own splits instead of receiving picture lists. `train(..., record_test=False)` leaves the test split out of the run record without opening it. The default stays `True`.
- **FR-002**: Seed run folders are named `<run_name>-seed<seed>`. `seeds.json` and the `<run_name>-seeds` folder keep their names.

## Success Criteria *(mandatory)*

- **SC-001**: A test makes three seed runs with fake data, with a guard against opening the test split, and evaluates all three on validation. It fails before the change and passes after it. No existing test changes.
- **SC-002**: `make check`, `make smoke` and `make security` pass.

## Out of scope

Training the real seeds. Repairing records of old seed runs: the Legion reports none for rung 4. Changing whether normal training hashes the test split file (the team lead decides). Without a test hash in its record, a seed run cannot be checked against the test list as it was when the run was made. The final evaluation still records the test list's hash when it uses it, and the split tests check that the file has not changed.
