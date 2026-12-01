# Feature Specification: Rung 5 run rules and tuned configs

**Feature Branch**: `task/125-rung5-tuned-configs` · **Created**: 2026-12-01 · **Status**: Rules saved before any rung 5 job. The tuned configs come after the searches.

**Input**: Run all of rung 5 on Amazon SageMaker, one job at a time ([Decision 11 and Decision 21](../../docs/design.md#decisions), [task 119](../119-sagemaker-training/spec.md)).

## In short

Rung 5 compares five losses on the rung 4 setup. This page saves the rules **before any rung 5 job starts and before any rung 5 score exists**, so a good or bad score cannot change them. After the searches, this task also adds one tuned config for each loss. **This page does not approve any job, upload, evaluation or use of the test set.**

## Setup (the same for every job)

| Setting | Value |
|---|---|
| Region and computer | `us-east-1`, one `ml.g6.2xlarge` (NVIDIA L4), normal pricing (no Spot), 50 GB disk |
| Price used for the estimates | $1.222 per hour |
| Image | AWS PyTorch training image, digest `sha256:13c7ceb8bf1ad52ca1b7f70c58677b79a2fc340c228785c0913725d50be4c2d6` |
| Code for the rung 4 check and searches | Commit `5436404174c80b185bdd55c679e23d00eb4580cf` |
| Precision | bf16 |
| Jobs at once | 1 |
| Search | Up to 20 trials for each loss, on 30% of the training products, 3 epochs, seed 0 |

## Rules

1. **Order:** contrastive, triplet, multi-similarity, ArcFace, then SupCon, for the searches and the full runs.
2. **Winner:** every loss gets one full run with its best search settings. First, evaluation on our own computer must reproduce each full run's validation score to within 0.005, as [task 119](../119-sagemaker-training/spec.md) requires. If one cannot be reproduced, stop and ask the team lead. Then the highest `selection_score` saved by the full runs (**validation** Recall@1) wins. If the best scores are exactly the same, the loss that comes first in rule 1 wins. Only the winner gets its 3 folds and its seeds 0, 1 and 2. All five losses are reported, including failed ones.
3. **Commits:** the tuned configs need a new commit. Compared with the rung 4 check's commit, only new config files, documents or tests may change ([decision 7](../119-sagemaker-training/spec.md#decisions)). This is checked with `git diff` before every job. Both commits are reported.
4. **Approvals:** the team lead approves exact plans in three groups: (a) the 5 searches; (b) the new code upload and the 5 full runs; (c) the winner's folds and seeds. Each job still has its own one-time approval, made only when it is that job's turn. Remind the team lead to check the AWS bill before each group. They check it themselves, and the group does not start until they have. For rung 5, they chose this instead of checking before every one-job batch.
5. **Next job:** it starts only after the last one is `Completed` and its downloaded files pass their hash checks. For a search, `trials.csv` must also show no failed trials. A trial that Optuna stops early on purpose (pruned) is not a failed trial. **Until all five searches have ended, read only each trial's state in `trials.csv`, not its score or settings.** In group (b), every uploaded file is checked before the first full run.
6. **Problems:** if a job fails, stops, runs out of time or is unclear, a search has failed trials, or a version does not fit in memory, **the whole group stops and the team lead decides**. Nothing is retried, replaced or skipped. Continuing needs a new yes. A used approval cannot be used again. If a version does not fit in memory, the team lead may change the plan for the whole rung only **before any rung 5 score has been seen**. After that, the plan stays the same, and the team lead decides how the failed version is reported.
7. **Scores never change the rules or time limits on this page.**

## Time limits and spending limit

The team lead raised the training limit for the rung 4 check and rung 5 from $40 to **$55**. The **$10** limit for uploads and tests is separate. The launcher's total is $65, so both limits are also checked by hand. These are limits on our estimates, not on AWS's bill. The account had credits when its plan was checked, but **nobody has checked when they expire or whether they cover SageMaker** ([research](../119-sagemaker-training/research.md)).

| Job | Contrastive, triplet, multi-similarity, ArcFace | SupCon |
|---|---|---|
| Search | 2.5 h, at most $3.16 each | 3.75 h, at most $4.69 |
| Full run | 1.25 h, at most $1.63 each | 2.75 h, at most $3.47 |
| 3 folds (winner only) | 5.75 h, at most $7.13 | 8.5 h, at most $10.49 |
| Seeds 0, 1 and 2 (winner only) | 3.5 h, at most $4.38 | 7.25 h, at most $8.96 |

Each cost includes $0.10 for other costs. The rung 4 check counts as its highest approved cost, $4.99 (a 4-hour limit), not the time it used. The highest total is **$43.82**, or **$51.76** if SupCon wins. **$19.45 is saved for group (c)** until the winner is known. **No retries are planned or budgeted.** A retry would need a new plan and a new yes.

**How the limits were chosen.** They use the rung 4 check's **total time only**: 6,639 billable seconds. We tried startup times of 3, 5 and 10 minutes; 60, 54, 48 and 42 epochs (early stopping cannot be seen in the total); and full, half or no overlap between loading pictures and training. Each run validates once before training and once after each epoch (`src/zen_glasses/train/runner.py:354-378`), so N epochs in total across rung 4's three seeds means N + 3 validations. We kept the cases that fit the total time with at least 5 seconds for each validation. Training speeds come from [paid test 2](../119-sagemaker-training/research.md): 0.382 + 0.293 s per 64 × 4 batch for triplet, and 0.700 + 0.591 s for SupCon. **We assumed the time depends only on the number of pictures:** one epoch takes as long as 209 of these batches (about 53,655 pictures), for rung 4's 32 × 4 batches and for every batch size rung 5 can choose. SupCon was tried with the same overlap and with none. Fold validations were scaled by their number of pictures. Each limit is the slowest result for that kind of job, plus 25%, rounded up to 15 minutes.

**What we do not know.** The total cannot show how long a validation took: 7 to 69 seconds all fit. Contrastive, multi-similarity and ArcFace were not timed, so we assumed they run as fast as triplet. The time assumption above was not tested at other batch sizes, and changes in AWS's speed were not measured. **The limits are estimates, not guarantees, and a job that runs out of time cannot resume.**

**Mistake.** While opening the rung 4 scores, Claude also saw `epoch_seconds` for each seed's best epoch. The team lead had said not to use per-epoch times. Claude had not set the limits yet, so it had seen those times before choosing them. They were not used in the calculation.

## Comparing rung 5 with rung 4

The team lead decided this on 2026-12-01, before the AWS rung 4 scores were opened:

- **Rung 4:** AWS seeds 0, 1 and 2 are the main result and get the one-time test use. The Legion results are reported separately, on validation only. Seeds from the two sets are never mixed.
- **Rung 5 on the test set:** the winner uses its three runs from the seeds job. Its separate full run is not tested, because it would use seed 0 twice. Each of the other four losses uses its one full run. All five are reported.
- **Rung 4 against the winner:** compare seeds 0 with 0, 1 with 1 and 2 with 2, on the same test pictures. For each pair, calculate **rung 5 Recall@1 minus rung 4 Recall@1** and report both 95% paired intervals. Also report the mean and range of each rung. Say rung 5 is "better" only if all three **product intervals** are above 0, and "worse" only if all three are below 0. Otherwise, or if any product interval is missing, say "no clear difference". This is an extra rule for the overall result. Each pair still follows the [usual rule](../../docs/training-and-data.md).
- **Rung 3 against rung 4:** rung 3 was trained on the Legion, so a test comparison mixes two setups. Say so, and also compare the Legion runs on validation. From how PyTorch works on CUDA, rung 4 should calculate its similarity matrix in bf16, and rung 3 should calculate its loss in float32. This was not run on CUDA to check, and the effect on Recall@1 was **not measured**. So a difference may not come only from batch-hard mining ("Rung 4's loss and bf16" in [training and data](../../docs/training-and-data.md)). Rung 3 still needs its final seeds.

The AWS rung 4 validation scores were opened after this decision. They did not change the rules or limits above. **Validation:** each evaluation command needs its own yes, and so does letting it look up `test.txt`'s path and file details. A validation command must never read the list's contents.

**Final test:** this needs its own plan, committed `results/targets.md` and the team lead's yes. Only then may the approved `--final` command read the test list, on our own computer and **after** it records the use. Commit each use record before the next final score.

## Tuned configs (after the searches)

Add `configs/rung5/<loss>_tuned.yaml` for each loss. Start from that loss's existing config. Change only the values its search chose, and `run_name`. Keep `data_dir: datasets/sop`. Do not copy the job's `best_config.yaml`, because its data path is from AWS. Do not change existing configs or tests. `validate_config` and all existing tests must pass. This pull request merges only after all five searches have ended, the team lead has decided about any failures, and every tuned config has been checked.

## Requirements

- `train-ladder`, `train-tune-on-validation`, `repeat-run-records` ([requirements](../../docs/requirements.md))
- **Experiment rules** ([RULES.md section 3](../../RULES.md)): fixed splits, test set used once, repeatable runs, fair comparisons, and everything reported.
- **Privacy rules:** no personal data. Only SOP pictures go to AWS, as before. **Speed target:** "one ladder rung trains in under 3 hours" (RULES.md section 4). Each job's time and the whole rung's total time are reported. With this many jobs, the whole rung will probably take longer than 3 hours.

## Success criteria

- **SC-001**: This page is on GitHub before the first rung 5 job starts.
- **SC-002**: Each result gives its config, commit, seed, job name and checked file hashes.
- **SC-003**: All five losses are reported, and the winner is chosen using rule 2.

## Out of scope

Rung 6, the test set, result tables (after rung 5), and any change to `src/`, `uv.lock`, the split files or existing configs.
