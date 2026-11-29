# Implementation Plan: The evaluation toolkit

**Branch**: `task/202-evaluation-toolkit` | **Date**: 2026-11-29 | **Spec**: [spec.md](spec.md)

## In short

```text
--split val:   check the split hash → rebuild the model → score → reproduces scores.json? → save
--split test:  --final? → git clean? → targets committed? → split hash? → setting and seed unused?
               → validation reproduced? → WRITE THE USE AND FLUSH IT TO DISK → open the test pictures → save
--against:     read both saved per_query.csv files → same split and pictures? → paired bootstrap
```

## Decisions

- **Both intervals** (team lead). Products come first because pictures of one product are alike, and treating them as unrelated usually makes the interval too narrow.
- **1,000 resamples** stays, as in `training-and-data.md` §8. The quick test "Backbone" used 10,000 and keeps its own numbers. The check for SC-002 can use 10,000 through the function's parameter.
- **Fixed gallery:** the bootstrap redraws the per-query results and does not search again. The interval covers which products were searched for, not a different gallery or a new training run.
- **Record first:** a use is recorded before the first test picture is opened. If scoring then crashes, the team lead decides what to do. Removing a line from the committed record shows up in the git history.
- **Clean git:** the commit saved with a test score must be the code that made it. The record itself is a change, so it has to be committed before the next `--final` run.
- **Limit:** the record protects one copy of the repository. Two laptops that have not shared their records could each score once. Run every final score from one up-to-date copy (the README says so).
- **`--config` loses `--split test`:** that option could read the test set with no protection. No test or script used it.

## Constitution Check

- Tests first. Honest experiments: the test set is guarded and recorded, the validation score must be reproduced, and pretrained and trained-by-us are named in every row.
- Privacy: none. No new dependency. Speed targets: none.

## Found in the review (2026-11-29)

Each problem got a test that failed first.

1. **A test result could be lost:** `--final --against X` used the test set and then failed if X had no saved result, so the score was never saved. A summary with the wrong columns did the same. Saving is now checked before the use is recorded. Two saved test results can be compared without scoring again, which was not possible before.
2. **Too many tries:** any number of seeds was allowed, and any number of variants in rungs 5 and 6.
3. **Rung 0 counted as fake,** because the spec said "without real pretrained weights". That was a mistake in the spec.
4. **It could not start on Windows,** where Python has no `fcntl`. The lock now also has a Windows version. A test only shows that the program starts without `fcntl`. The lock has not been tried on Windows.
5. **Out-of-date comparisons** stayed in the summary after a run's validation score changed.
6. **With no queries,** Recall@K was reported as 0. It is now empty.

## Checked on the real validation runs (M5 MacBook Air, 2026-11-29; the test set was not used)

Rungs 1 and 2 and the DINOv2 comparison give the Recall@1 and Recall@5 already reported. With 10,000 resamples, DINOv3 minus DINOv2 is +5.9 points (products +4.96 to +6.82), and the four picture counts in `backbone.md` (4,009, 484, 136 and 1,267) match exactly. The runs' own files did not change.
