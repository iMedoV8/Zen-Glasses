# Implementation Plan: Train rungs 5 and 6 on SageMaker

**Branch**: `task/119-sagemaker-training` | **Date**: 2026-11-30 | **Spec**: [spec.md](spec.md) | **Research**: [research.md](research.md)

## In short

```text
user: account, login, GPU quota, terms, private S3, billing alerts, cost limits
our launcher: show plan → user approves this exact plan and cost → start (once)
each job: one commit + one config + train/val pictures → our training code
          run folder and log → /opt/ml/checkpoints (saved during the job) → S3
back home: check hashes → reproduce validation → report every run, including failures
```

## Steps, each with its own approval

| Step | What happens | Who approves |
|---|---|---|
| 0. Plan | The team lead reviews this plan and the open decisions. **Approved on 2026-11-30**, with free read-only account checks. The other decisions are still open | Team lead, before code |
| 1. Code | Launcher and job script, tested with a fake AWS client. The pull request is reviewed and merged. No AWS calls | Normal pull request rules |
| 2. Account | The user already has an account with free credits. It is on the **Paid** plan (checked on 2026-11-30). **First, the user checks the credits' expiry date and covered services.** The user then sets up private storage and limited permissions (done by Claude on 2026-11-30, when the team lead asked), checks AWS's terms, asks for quotas and adds billing alerts. **Storage may cost money** | The user approves any cost first |
| 3. Paid test | One short job on each computer type being compared. No results are used to choose a model | Team lead approves each plan and its highest cost |
| 4. Rung 4 check and rung 5 | The rung 4 check was approved and run first. Then approve rung 5 in three groups ([task 125](../125-rung5-tuned-configs/spec.md)): the 5 searches, the code upload and 5 full runs, then the winner's folds and seeds. Each job keeps its own exact plan and one-time approval. Choose the winner using validation | Team lead, before each batch of jobs |
| 5. Rung 6 | Set the rung 5 winner's loss in the rung 6 configs and choose the computer. Approve the searches, full runs, and the winner's folds or seeds in separate batches | Team lead, before each batch of jobs |

Rung 4 on the Legion can continue while steps 0 to 3 happen. **No step is approved just because an earlier one was.**

## Design

- **The same code:** the job script calls `train`, or the existing search code for searches, folds and seeds. It changes only `data_dir` and where `runs/` is saved. Single full runs use `record_test=False`.
- **Root sign-in:** the team lead chose root on 2026-11-30 (FR-001a). These checks limit our launcher, but they cannot limit other programs that use the same sign-in. Before any upload or job, the launcher checks the profile, Region and account type. It matches the account to the one the user approved, without printing or saving its number in the project. If anything differs, it stops. The user signs out when the work is done.
- **The code package** comes from one clean commit on GitHub's `main`. It includes `configs/`, `src/`, the train and validation lists and the commit's SHA, but no test list or Git login. The record must use that SHA even without a Git folder. This small change to `records.py` needs its own test.
- **Pictures:** the package is made only from the train and validation lists. Its file hash list is checked before and after upload. Use File mode, so training starts after all the pictures are on the job's computer. Before making the final package, check whether fewer, larger files download faster. This must not change the pictures themselves.
- **Software:** choose an official AWS PyTorch image and pin its digest. Install our exact package versions without replacing its GPU PyTorch. PyTorch differs from the Legion's unless the paid test shows an approved image with the same version. Record this difference. The rung 4 check measures how its scores compare.
- **Starting weights:** the job downloads the same DINOv3-small file as our other runs, and checks its SHA-256 before training (FR-006).
- **Approvals:** uploads, paid tests and training batches each need their own approval file. Settings, plans, approvals and the list of used approvals all stay on the user's computer, outside git. Before its first AWS change, the launcher marks the approval as used. If the start then fails, it never retries by itself.
- **Outputs:** SageMaker's checkpoint folder holds `runs/`, the log and a list of file hashes. Each job has its own S3 folder. Files still being written when a job fails may be incomplete.
- **Time limits:** each job's limit comes from the paid test, not from Legion estimates. It includes time to download, train and upload. If it runs out, the job may be stopped and **cannot continue**.
- **Computers to test:** `ml.g5.2xlarge` and `ml.g6.2xlarge`. EC2's pages list a 24 GB GPU and 8 vCPUs for both sizes. Add a 4xlarge with 16 vCPUs only if the test shows that picture loading needs more CPU. Check that the chosen Region has them, and that the account has quota for them. Any other choice is added here before its paid test. A bigger computer is chosen using time, memory and cost, never scores.
- **Talking to AWS:** the launcher runs the AWS command-line tool that is already installed, so there is **no new Python package**. The approved plan used `boto3`. That was changed after approval on 2026-11-30, because even as an optional dependency it would change a package that training also uses (research.md). Every AWS command goes through one function that allows only the listed actions. Tests replace that function's runner with a fake, so they never run the real tool. No SageMaker-specific training library is needed.

## Cost rule

The price comes from AWS's current calculator for the exact Region and computer. For each batch:

`highest planned job cost = jobs × hours allowed for each job × price per hour`

The user then adds the other costs: pictures and results in S3, requests, data downloaded, logs, and taxes. The team lead approves a highest amount for **each batch** and one **total** amount. The launcher refuses above either amount, counts completed and running jobs, and shows how it worked out the total. It cannot see charges that were not entered or have not reached the bill, so the user must check the actual bill before each batch. For rung 5, the team lead chose to check it before each of its three groups instead ([task 125](../125-rung5-tuned-configs/spec.md)). Billing alerts are extra warnings, not a hard stop.

**Not yet known:** when the credits expire, whether they cover SageMaker, how long validation takes on the GPU, the real cost, or whether versions that were not tested fit. [research.md](research.md) has the paid tests' results. The training times estimated from them do not include validation.

## Constitution Check

- Tests first: no real AWS calls, keys, training or test data in automated tests.
- Privacy: only approved SOP train and validation pictures leave the laptop, to private storage. Our documents say that SOP's official page gives no licence and that its pictures must never be redistributed. Whether they may be copied to private S3 storage has **not** been checked. On 2026-11-30 the team lead decided not to check, because this is a local course project. **That decision does not approve an upload, or say that the terms allow it.** If the team lead later decides not to upload them, use a training service where it is allowed, or keep training locally.
- Experiments: "the test set is used once", "repeatable runs", "fair comparisons" and "report everything". Validation alone chooses settings. Speed: measured in the paid test.
- Security: every permission must be as small as possible, and secrets stay outside the project. `RULES.md` asks for a second review of changes to what is sent to the cloud. On 2026-11-29 the team lead decided to continue without the team's review. The pull request says so, and never claims there was a review.

## Risks

| Risk | What we do |
|---|---|
| The root sign-in can change or delete almost anything in the account | The launcher's fixed list of actions and resources, one-time approvals, no deleting, a limited job role, and signing out after the work. **This does not limit other programs that use the sign-in** |
| Only one job at a time for each computer type | Run a rung's jobs one after another, or the user asks AWS for a higher limit. Never split a rung over different computer types to go faster |
| The credits run out, expire or do not cover SageMaker, and AWS charges the account's payment method | Check the credits before every batch. Never count on credits as a spending limit. Download and check the results after each batch |
| Cost is too high or unknown | Dry run, time limits, one-time approval and a total limit. Stop and ask before going over |
| Jobs cannot continue after stopping | Save files during the job. Do not use Spot. A new attempt needs its own approval |
| Picture loading is slower than the GPU | Measure it in the paid test. Any fix is its own task before rung 4's cloud check |
| Software differs from the Legion | Run rung 4's 3 seeds in the cloud, with the same image and computer as rung 5. Report both setups |
| A version does not fit | Report it. The team lead changes the plan for the whole rung before its scores are seen |
| A private key or private file leaks | Never store keys. Check what is sent, use private S3 and limited permissions, and stop if a check fails |
