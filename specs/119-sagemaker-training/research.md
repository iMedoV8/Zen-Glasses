# Research: SageMaker training jobs (checked 2026-11-30)

Sources are AWS's own pages. "Not found" means the page did not give the answer, not that the answer is no. Check every figure again before spending money.

| Question | What was found | Source |
|---|---|---|
| **This account's limits in `us-east-1`** (read with our login, changing nothing) | **1** training job at a time for each of `ml.g5` and `ml.g6` xlarge, 2xlarge and 4xlarge, and **4** computers across all training jobs. All can be raised on request. The longest job is listed as 432,000, without a unit. A limit does not mean a computer is free when a job starts | Service Quotas |
| **Training price per hour in `us-east-1`**, on demand, in force from 2026-11-01 | `ml.g5.xlarge` $1.408, `ml.g5.2xlarge` $1.515, `ml.g5.4xlarge` $2.03. `ml.g6.xlarge` $1.127, `ml.g6.2xlarge` $1.222, `ml.g6.4xlarge` $1.654. **Storage, data transfer, logs and taxes are extra.** The G6 Spot training rows list the same prices as on demand. No Spot rows were listed for G5. A cheaper price per hour does not mean a cheaper job: the paid test measures speed | AWS Price List |
| **This account's plan** | **Paid**, active, with credits left. The balance is kept out of this repository. Credits' expiry date and covered services: **not checked**. Reading the plan and balance is free | `GetAccountPlanState`, [Free Tier FAQs](https://aws.amazon.com/free/free-tier-faqs/) |
| Using the `aws login` sign-in from Python | It needs boto3 1.41.0 or later, with the AWS Common Runtime (`crt`). **Tried, then removed:** `boto3[crt]==1.44.2` as an optional dependency moved `python-dateutil` from 4.0.0 to 2.9.0 in the shared lock file, so every computer's next setup would get it, including the Legion's. It also added a botocore released that day. The installed AWS command-line tool (2.42.7) already works with this sign-in and changes no Python packages, so the launcher uses that | [boto3 credentials](https://docs.aws.amazon.com/boto3/latest/guide/credentials.html), `uv.lock` before and after |
| Starting our own script in AWS's image | `ContainerEntrypoint` and `ContainerArguments` replace the image's own start command. Each takes up to 100 texts of up to 256 characters | [AlgorithmSpecification](https://docs.aws.amazon.com/sagemaker/latest/APIReference/API_AlgorithmSpecification.html) |
| GPU access for new accounts | The default is **0** for `ml.g5.2xlarge` and `ml.g5.4xlarge` training jobs, and it can be raised on request. Only a machine summary of the page was read for `ml.g5.xlarge` and the `ml.g6` sizes. It also said 0, so check the account itself. Default limit on instances across all training jobs: **4** | [Quotas](https://docs.aws.amazon.com/general/latest/gr/sagemaker.html) |
| Time limit for a job | The default is 1 day. At the limit, SageMaker sends SIGTERM and waits 120 seconds before it ends the job. The API allows up to 28 days. The quota page lists 432,000 for an account's longest training job, without a unit | [StoppingCondition](https://docs.aws.amazon.com/sagemaker/latest/APIReference/API_StoppingCondition.html), quotas page |
| When files are saved to S3 | `/opt/ml/model` and `/opt/ml/output/data`: only when the job ends. `/opt/ml/checkpoints`: **during** the job. What happens to the first two folders if a job fails: not found | [Storage folders](https://docs.aws.amazon.com/sagemaker/latest/dg/model-train-storage-env-var-summary.html) |
| Getting the pictures | In File mode, training starts only after the whole dataset has downloaded. Download time depends on the dataset size, number of files and average file size | [Training data](https://docs.aws.amazon.com/sagemaker/latest/dg/model-access-training-data.html) |
| Cheaper Spot jobs | They can be interrupted. AWS recommends checkpoints unless a job finishes quickly. **Our code cannot resume, so this task does not use Spot** | [Spot training](https://docs.aws.amazon.com/sagemaker/latest/dg/model-managed-spot-training.html) |
| Price | **Not on this page.** The Price List row above has the prices for `us-east-1` | [Pricing](https://aws.amazon.com/sagemaker/ai/pricing/) |
| Free tier | For training, the page lists m4.xlarge or m5.xlarge hours. These have no GPU. It did not mention GPU training | Pricing page |
| Budget alerts | Data is updated up to three times a day, usually 8–12 hours apart. Costs can pass the limit before an alert arrives, so **an alert is not a spending limit** | [AWS Budgets](https://docs.aws.amazon.com/cost-management/latest/userguide/budgets-managing-costs.html) |
| GPUs and processors (EC2 pages, not SageMaker) | G5: A10G, 24 GB. G6: L4, 24 GB. For both: xlarge has 4 vCPUs, 2xlarge has 8 and 4xlarge has 16 | [G5](https://aws.amazon.com/ec2/instance-types/g5/), [G6](https://aws.amazon.com/ec2/instance-types/g6/) |
| PyTorch image | The GPU training image for SageMaker that was found has PyTorch 2.10, Python 3.13 and CUDA 13.0. Part of the page was not read. **The Legion uses PyTorch 2.15 and Python 3.12** | [Available images](https://aws.github.io/deep-learning-containers/reference/available_images/) |
| Free credits | The user says the account already has credits. Their expiry date and covered services have not been checked. The Credits page shows the balance and expiry date, and credits only pay for the services they cover. After they run out, a Paid plan is billed at normal rates | [Billing guide (PDF)](https://docs.aws.amazon.com/pdfs/awsaccountbilling/latest/aboutv2/awsaccountbilling-aboutv2.pdf), [Free Tier FAQs](https://aws.amazon.com/free/free-tier-faqs/) |
| Free plan (**this account is on the Paid plan**, so this row is background only) | It blocks some AWS services. It ends after 6 months or when the credits are used up, whichever comes first. **The account then closes automatically, and its resources and data can no longer be used.** AWS keeps the data for 90 days, and upgrading to a Paid plan within that time restores access. Whether the Free plan allows SageMaker GPU training: not found. The pages disagree on whether credits expire after 6 or 12 months, so use the date shown in the account | [Free Tier FAQs](https://aws.amazon.com/free/free-tier-faqs/), [Free Tier](https://aws.amazon.com/free/), [terms](https://aws.amazon.com/free/terms/) |

## Picture loading, measured on the M5 MacBook Air

Real SOP training pictures were loaded and prepared as `runner.py` does now, but no model was trained and `test.txt` was blocked. A batch of 128 took a median of **0.14 s** (0.14–0.25 s over 12 batches), or about 1 minute per epoch of 419 batches. The laptop was on battery. Preparing 4 pictures at once took 0.06 s, but that was a timing check only, because the random edits would not be repeatable.

The Legion's rung 3 log gives a median of 312 s of training per epoch, without validation. **Picture loading was not timed there**, so this does not explain why its GPU was busy only 35% of the time on average during the rung 4 search. A cloud processor may be slower than this laptop's, so the paid test must time picture loading too.

## First paid test: one `ml.g6.2xlarge`, 2026-12-01

The team lead approved this one test, with a highest estimated cost of $1.48. Job `zen-test-g6-gpu` ran commit `ccbba4e` with AWS's PyTorch 2.10 image (digest starting `13c7ceb8`; PyTorch 2.10.0+cu130, torchvision 0.25.0+cu130). AWS reported **300 billable seconds**, or about $0.10 for the computer at $1.222 an hour. Storage, logs and taxes are extra. **The AWS bill has not been checked.** The test made no score and kept no model. The downloaded files matched their hashes. They are not in git.

The GPU is an NVIDIA L4 with 23.7 GB and **native bf16**. Our packages installed without changing PyTorch or torchvision, and DINOv3's SHA-256 matched. Each set-up used bf16, 64 products with 4 pictures each, 5 warm-up steps and 20 measured steps. Times are medians for one batch, and loading includes moving the pictures to the GPU. Memory is the peak allocated, and the peak reserved is in brackets.

| Set-up | Result | Loading | Training step | Loading's share | Memory, GB |
|---|---|---|---|---|---|
| Rung 5, triplet (last 2 blocks) | Completed | 0.697 s | 0.292 s | 70% | 2.4 (2.8) |
| Rung 5, SupCon (last 2 blocks, 2 views) | Completed | 1.200 s | 0.588 s | 67% | 4.6 (5.6) |
| Rung 6, full fine-tuning, triplet | Completed | 0.697 s | 0.661 s | 51% | 11.9 (13.9) |
| Rung 6, full fine-tuning, SupCon (2 views) | **Out of memory** | – | – | – | 20.6 (23.4) when it failed |

- **Picture loading was too slow.** The team lead approved fixing it before any training ([task 123](../123-picture-loading/spec.md)). These times are from before that fix. The second paid test below shows the new times.
- **Full fine-tuning with SupCon did not fit** with 64 × 4 pictures. Smaller batches were not tested. This matters only if SupCon wins rung 5. The team lead decided what to do before any scores were seen: if SupCon wins, all of rung 6 uses at most 32 × 4 ([Decision 21](../../docs/design.md#decisions)). With two views, that is 256 images per step, as many as the full triplet set-up that fitted. **It has not been tested.** A G5 GPU also has 24 GB, so it would probably run out too, but this was not tested.
- **The G5 test has not been run.** It needs its own plan and approval.
- **Uploads:** two approved uploads stopped partway (tasks 121 and 122). In the first, only the 3 code files arrived, and its exact cause is not known. The second stopped because the laptop's lid was closed. The third worked: all 38 files match the local ones in size, SHA-256 and encryption. The last 36 files took about 10 minutes.

## Second paid test: same setup, new picture loading, 2026-12-01

The team lead approved the code upload (3 files, up to $0.01) and this test (up to $0.72). Both worked. Job `zen-test-g6-2-gpu` ran commit `6014ad3`, with the same computer type, image, pictures and starting weights as the first test. **Our code was the only planned difference.** AWS reported **270 billable seconds**, or about $0.09 for the computer. The job waited about 14 minutes for a computer, which was not in the billable time. The two tests together used about $0.19 of computer time. **The AWS bill has not been checked.** The test made no score and kept no model. The downloaded files matched their hashes. They are not in git.

| Set-up | Loading before → now | Training step before → now | 20 epochs before → best case now |
|---|---|---|---|
| Rung 5, triplet | 0.697 → **0.382 s** (1.8 times faster) | 0.292 → 0.293 s | 69 → 27 min |
| Rung 5, SupCon | 1.200 → **0.700 s** (1.7 times faster) | 0.588 → 0.591 s | 125 → 49 min |
| Rung 6, full fine-tuning, triplet | 0.697 → **0.386 s** (1.8 times faster) | 0.661 → 0.663 s | 95 → 46 min |
| Rung 6, full fine-tuning, SupCon | **Out of memory again** (20.6 GB allocated) | – | – |

- **The last column is an estimate.** It uses 209 batches of 256 pictures per epoch. "Before" adds loading and the training step. "Best case now" uses only the slower of the two, as if loading ahead worked perfectly. The paid test does not load ahead, so this has **not** been measured on AWS. It also leaves out validation, start-up, storage, logs and taxes.
- For both rung 5 set-ups, loading is still slower than the GPU step, so the GPU will still wait sometimes. Rung 6's full triplet set-up is now limited by the GPU.
- Each test ran once, on one computer, with 20 measured steps for each set-up. The medians do not show how much times vary between jobs.
