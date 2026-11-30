# Tasks: Train rungs 5 and 6 on SageMaker

**The team lead approved the spec and plan on 2026-11-30, so T001 can start.** Tests come before the code they check; each is shown failing first. No task here starts a paid job.

- [x] T001 Tests, then the code and picture packages: one clean commit, only approved files, correct hashes, and nothing from the test split (scenarios 3 and 4).
- [x] T002 Tests, then run records: the real commit, image digest, computer, starting weights' hash and bf16 check. Older runs and existing tests still work (scenario 5).
- [x] T003 Tests, then the job script: every allowed mode keeps its settings, opens no test data, and saves its files during the job. Failed jobs are reported (scenarios 3 to 6).
- [x] T004 Tests, then the launcher: shows the plan by default and makes no AWS calls without `--start`. Starting needs an exact one-time approval. Test changed prices, time limits, commits and plans, limits on jobs at once, names that were already used and failed start requests. Test that it refuses any other profile, account, Region, bucket, folder, role or AWS action, and that jobs never get the user's sign-in (scenarios 1 and 2, FR-001a).
- [x] T005 Tests, then checked downloads: missing or changed files are refused, results are never overwritten, and failed runs are kept (scenario 7).
- [x] T006 Tests, then the paid-test command, using a tiny fake model without AWS. It checks memory, time and bf16 but keeps no model and makes no validation score (FR-005).
- [ ] T007 Setup, cost, shutdown and restore guide in `docs/README.md`. Privacy rules and S3 rules in `docs/system.md` or `docs/training-and-data.md`.
- [ ] T008 Gate: `make check`, `make smoke`, `make security`. The PR says that no dependency was added, and gives the list of files that would be uploaded.

After the code is merged, the steps in `plan.md` still need their own approvals. The plan and remaining credits were checked on 2026-11-30 (research.md). The user still checks the credits' expiry date and covered services before anything else, and does the account and payment setup. The paid test and training are not started by this task.
