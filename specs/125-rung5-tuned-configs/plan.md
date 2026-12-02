# Implementation Plan: Rung 5 run rules and tuned configs

## In short

Save the rules first, run the searches, then add five small config files. There is no new code and no new package.

## Steps and files

1. **Before any job:** add this task's documents, and update the spending limit in `docs/design.md` (Decision 21) and `specs/119-sagemaker-training/spec.md`. Open a draft pull request and do not merge it yet.
2. **After all five searches end:** open their checked `best.json` files and full `trials.csv` files. Until then, read only the trial states. Write the new values by hand into `configs/rung5/<loss>_tuned.yaml`, starting from that loss's existing config. Compare them with its `best_config.yaml`.
3. **Check:** run `validate_config` for each new file, then `make check`, `make smoke` and `make security`. Use `git diff` against `5436404` to confirm that only new configs, documents or tests changed.

## Rules touched

- **Experiment rules:** fair comparisons, repeatable runs, fixed splits, and validation data only.
- **Privacy rules:** none, because this task adds no personal data.
- **Speed target:** rung training time. It is reported, and the target is not promised.

## Constitution check

The training ladder comes first, experiments stay honest, and the plan stays simple. Tests come first: existing tests check every config. No `src/` change is planned, and a new test is added only if one is needed.

## Review

A different AI model reviews each change. The pull request says **no teammate reviewed it**. An AI review is not a teammate review.
