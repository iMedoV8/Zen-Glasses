# Tasks: Rung 5 run rules and tuned configs

## Before any rung 5 job

- [x] T001 Write `specs/125-rung5-tuned-configs/spec.md`, `plan.md` and `tasks.md` with the rules, limits, comparison and mistake.
- [x] T002 Update the spending limit in `docs/design.md` (Decision 21) and `specs/119-sagemaker-training/spec.md`.
- [x] T003 Run `make check`, `make smoke` and `make security`. Get a review from a different AI model. Push, and open a draft pull request that says no teammate reviewed it. **Do not merge it.**
- [x] T004 Show the team lead the five exact search plans and their total. Remind them to check the AWS bill. Wait for their yes.

## During the searches

- [x] T005 After **each** search, and before the next one starts: check that the job is `Completed` and that its downloaded files match their hashes. Then read **only** the trial states in `trials.csv`. If anything failed or is unclear, stop the group and ask the team lead.

## After all five searches end

The team lead decides about any failures first. Only then open the scores and settings.

- [x] T006 Run the existing config tests first. Then add `configs/rung5/contrastive_tuned.yaml`, `triplet_tuned.yaml`, `multi_similarity_tuned.yaml`, `arcface_tuned.yaml` and `supcon_tuned.yaml`.
- [x] T007 Check each new file against its original config, the search result and `validate_config`. Run the existing tests, including `tests/unit/test_config_check.py`.
- [ ] T008 Use `git diff` against `5436404` to check that only new configs, documents or tests changed. Run the local checks, and get a review from a different AI model. The pull request says no teammate reviewed it. The team lead chose to continue without one, and `RULES.md` is unchanged. Merge only when all four required checks pass on the exact commit.
