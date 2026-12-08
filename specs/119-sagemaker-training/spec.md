# Feature Specification: Train rungs 5 and 6 on SageMaker

**Feature Branch**: `task/119-sagemaker-training` · **Feature folder**: `specs/119-sagemaker-training` · **Created**: 2026-11-30 · **Status**: Plan approved by the team lead on 2026-11-30. The approval covers the code, tested with a fake AWS, and free read-only checks of the account. **It does not cover uploads, storage, account changes or paid jobs.**

**Input**: On 2026-11-30 the team lead approved SageMaker, after asking to train rungs 5 and 6 on a powerful cloud service in the same way as on the Legion. [Decision 11](../../docs/design.md#decisions) now allows it. **The decision does not approve any spending.**

## In short

Run our existing training commands as SageMaker training jobs, several at a time. Training settings stay the same. Test pictures and the test list never leave the laptop. First comes a short paid test, then rung 4's tuned setting with rung 5, then rung 6. No job can start without the team lead's approved cost.

**Words used here:** a *training job* is one rented computer that runs one command and then shuts down. *S3* is AWS storage. A *quota* is how many computers AWS lets an account use at once. An *image* is the ready-made software a job starts with.

## User Scenarios & Testing *(mandatory)*

1. **Check first.** The launcher only shows its plan unless told to start. It lists each job's commit, config, mode, image, computer type, time limit and highest possible cost. It also adds up the cost of all the jobs.
2. **Start only approved jobs.** `--start` works only if an approval file outside git matches the plan exactly. The file holds a hash of the full plan, and the price and limit the team lead approved. The launcher refuses if anything changed, the cost is over the limit, the commit is not on GitHub's `main`, tracked files have changed, or a job with that name has already been started. Any approval allows one start only, and it is used up even if the start fails. An upload needs the same kind of approval.
3. **Same training.** A job runs the existing `train`, `--mode search`, `--mode folds` or `--mode seeds` code on one config. It may change only where pictures are read and results are saved. The config's values stay the same, including the batch size and search choices.
4. **No test set.** The upload contains only the pictures named in `train.txt` and `val.txt`. The code sent to AWS does not include `test.txt`. A single run uses `record_test=False`. A test proves that neither the pictures nor the code include anything from the test split, and that no job opens it.
5. **Honest records.** Every run record has the real commit (never "unknown"), the config, seed, data hashes, versions, GPU name, image digest, computer type and `precision_used`. A paid training job stops before its first step if the GPU cannot run bf16 itself.
6. **Keep results.** Run folders and the full log go to SageMaker's checkpoint folder, which is saved to S3 during the job. This protects files that have already been saved. It does **not** let a job continue from where it stopped. A failed job is reported, its files are kept, and it never reuses an old output folder.
7. **Bring results back.** The downloaded files' hashes are checked against the job's list. Evaluation must reproduce each main run's validation score within the existing limit, and folds are checked against their own records. Nothing is deleted from S3 until the copies are checked and the team lead agrees.

## Requirements *(mandatory)*

| Requirement | Defined in | Shown to be met by |
|---|---|---|
| `train-ladder` (rungs 5 and 6) | [docs/requirements.md §13](../../docs/requirements.md#13-training-and-evaluation) | Scenario 3; results come later |
| `repeat-run-records` | same | Scenarios 2, 5 and 7 |
| `train-tune-on-validation` | same | Scenario 4 |
| Nothing personal or secret in git; downloads and licences | [RULES.md §2](../../RULES.md) | Tests; the team lead checks the terms before any upload |

- **FR-001 Launcher**: a small command outside the training code. It shows the plan by default, uses the AWS login set up on the user's computer, and never asks for, prints or saves keys.
- **FR-001a Root sign-in**: on 2026-11-30 the team lead chose to use the account's root sign-in, after being told that it has almost full control of the account. Because AWS does not limit what root can do here, **our launcher must**:
  - It uses only the named profile, one Region, one private S3 bucket and folder, one job role, and a fixed list of AWS actions. A test makes it refuse everything else.
  - It never changes users, roles, permissions, billing, quotas or account settings, and never touches resources that this task did not create. The user does any account setup. **Exception:** on 2026-11-30 the team lead asked Claude to do the setup. Claude used the AWS command-line tool, not the launcher, to make one empty private bucket and one limited job role with the guide's permissions. Claude then read both back from AWS.
  - It deletes nothing. It may stop only a job it started, and only when the team lead asks.
  - Root sign-in details are never sent to a job, saved in the project, printed or logged. Jobs use their own limited role (FR-003).
- **FR-002 Job script**: runs inside the job and calls our existing code. It does not copy or change how training works.
- **FR-003 Private storage**: S3 blocks public access and encrypts files. The job's AWS role can only read its inputs, write its results, use its image and write its own logs. Faces, voices, headset clips, test data and weights from other tasks are never uploaded. The same rules apply to Zen Lookalikes pictures, but they are not part of this task.
- **FR-004 Safe costs**: one computer per job, no Spot, no automatic retries and no computers kept running between jobs. Every job has a time limit. The launcher counts jobs already running. It refuses to go over the approved number of jobs, up to AWS's limit. It never waits and starts more jobs later: a batch with more jobs than free places is refused. The highest cost is `computers × hours allowed × the price the user entered`, plus storage, data transfer, logs and any taxes that apply. This is an estimate, not a bill or a guaranteed limit.
- **FR-005 Paid test**: runs real training steps, but produces no validation score and no model that is kept. It times picture loading and training steps, measures peak GPU memory, and checks native bf16. It covers 64 × 4 triplet and SupCon batches, and full fine-tuning with the largest batch planned for it. Running out of memory is reported; the batch size is never lowered automatically.
- **FR-006 Starting weights**: the job downloads the pretrained DINOv3-small file from its official page. Before any training, it checks the file's SHA-256 against the hash in the approved plan, records it, and stops if it differs. It then blocks further model downloads, so training uses the checked file. Our own trained weights are never uploaded.

## Keeping the comparison fair

1. **Same setup:** every job in one rung uses the same computer type, image digest, package versions, training code, precision and search budget. The **code commit** may change within a rung, and between the rung 4 check and rung 5, only as decision 7 allows. **Changed on 8 December 2026 by the team lead:** to run three jobs at once, jobs may use `ml.g6.xlarge`, `ml.g6.2xlarge` or `ml.g6.4xlarge`. All three have one NVIDIA L4 GPU and use the same image, packages, code, precision and search budget; they differ in processors and memory, which can change picture loading and so the exact numbers slightly. Each result records its computer type (`instance_type` in the run record), and the report says which ran where. Rung 5's seeds already ran on `ml.g6.4xlarge`.
2. **Rung 4 check:** before looking at rung 5's scores, run `rung4_tuned` with seeds 0, 1 and 2 on **rung 5's setup**. Rung 5 is compared with this cloud rung 4. The Legion's rung 4 results are kept and reported too. Differences between the two are differences between whole setups, not just GPUs.
3. **All versions:** rung 5 runs all five losses, including triplet. Rung 6 runs all ten styles, including `last2`. Failed versions are reported. Rung 6 starts only after rung 5 has a winner. If rung 6's setup differs, rung 5's winner is run there again with the same 3 seeds.
4. **Choose before the scores:** the Region, computer, image, jobs at once, limits, search trials and the plan for versions that do not fit are all chosen first. If a version does not fit its planned batch, the team lead changes the plan for the whole rung before its scores are seen.
5. **Final test:** the test set is used only in the planned final evaluation, on our own computer. It is never used on SageMaker.

## Decisions

Items 2 to 7 are settled. In item 1, the credits and each batch's limit are still open. [Decision 21](../../docs/design.md#decisions) has the choices for rungs 5 and 6.

1. **Cost:** the credits' expiry date and covered services, the Region, a total spending limit and a limit for each step. The account is on the Paid plan and has credits left. The limits and prices in `us-east-1` are in [research.md](research.md). On 2026-11-30 the team lead set **$10** in total for uploads and paid tests. On 2026-12-01 they set **$40** in total for the rung 4 check and rung 5, then raised it to **$55** before any rung 5 job ([task 125](../125-rung5-tuned-configs/spec.md)). Rung 6 needs its own limit. **These limits do not approve any job.** They limit our estimates, not AWS's bill. The launcher has one total limit, which counts uploads, tests and training together. It was raised to $50 for the first training plan, and then to $65. The $10 and $55 limits must also be checked separately. **Still needed:** the credits' expiry date and covered services, and a limit for each batch. When the credits run out, AWS charges the account's payment method.
2. **Search trials (decided 2026-12-01):** up to 20 for **each version**. The documents now agree, and the configs already had 20. **Changed on 8 December 2026, before any rung 6 score:** rung 6 uses 10 for each version.
3. **Folds (decided 2026-12-01):** 3 folds for the **winner only** in rungs 5 and 6. The detail table in `training-and-data.md` had asked for folds for every version, and now matches.
4. **Final models (decided 2026-12-01):** every version gets one full run with its best search settings. The highest full-run validation Recall@1 wins. The winner also gets 3 folds and seeds 0, 1 and 2.
5. **After the paid tests (decided 2026-12-01):** `ml.g6.2xlarge`, one job at a time. The team lead decided this for the rung 4 check and rung 5 when approving the first training plan ([task 125](../125-rung5-tuned-configs/spec.md)). The account's limit is now **1 job at a time for each computer type**. A rung must use one computer type, so its jobs run one after another unless AWS raises the limit.
6. **Picture loading (fixed 2026-12-01, [task 123](../123-picture-loading/spec.md)):** tests and comparisons showed the same pictures, order and random edits. On AWS, loading is 1.7 to 1.8 times faster ([research.md](research.md)).
7. **Different commits, configs only (decided 2026-12-01, before the rung 4 check):** each version's tuned config is added to git between its search and its full run, so the commit changes. The commit may change within a rung, and between the rung 4 check and rung 5, only when nothing but **new config files, documents or tests** changed. `src/`, `uv.lock`, the split files and all existing configs must be identical. Compare the two commits with `git diff` before every batch, and give both commits in the results. Anything else needs the team lead's decision first. Each new commit also needs its own small code upload, and the approval shows its cost. The launcher does not make this comparison itself, so it is done by hand.

## Success Criteria *(mandatory)*

- **SC-001**: Tests with a fake AWS client cover every scenario that can run locally. They use fake pictures and **make no AWS calls**. Existing tests do not change.
- **SC-002**: Without `--start`, tests show that the launcher makes no AWS calls and starts nothing. With `--start`, it refuses every plan that does not match its approval.
- **SC-003**: After approval, one small paid test shows that the files come back correctly. It reports the measurements for FR-005. A bill, not the estimate, gives the actual cost.
- **SC-004**: `make check`, `make smoke` and `make security` pass.

## Out of scope

Signing in to the user's existing AWS account, changing its plan, entering payment details or keys, approving AWS's terms, asking for quotas and approving spending (**the user does these**). Rungs 7 and 8, which need recordings. Continuing interrupted jobs, Spot, several GPUs for one job, SageMaker's own search, and changes to the model, loss, splits or final evaluation.
