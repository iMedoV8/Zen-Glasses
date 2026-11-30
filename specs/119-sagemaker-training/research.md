# Research: SageMaker training jobs (checked 2026-11-30)

Sources are AWS's own pages. "Not found" means the page did not give the answer, not that the answer is no. Check every figure again before spending money.

| Question | What was found | Source |
|---|---|---|
| GPU access for new accounts | The default is **0** for `ml.g5.2xlarge` and `ml.g5.4xlarge` training jobs, and it can be raised on request. Only a machine summary of the page was read for `ml.g5.xlarge` and the `ml.g6` sizes. It also said 0, so check the account itself. Default limit on instances across all training jobs: **4** | [Quotas](https://docs.aws.amazon.com/general/latest/gr/sagemaker.html) |
| Time limit for a job | The default is 1 day. At the limit, SageMaker sends SIGTERM and waits 120 seconds before it ends the job. The API allows up to 28 days. The quota page lists 432,000 for an account's longest training job, without a unit | [StoppingCondition](https://docs.aws.amazon.com/sagemaker/latest/APIReference/API_StoppingCondition.html), quotas page |
| When files are saved to S3 | `/opt/ml/model` and `/opt/ml/output/data`: only when the job ends. `/opt/ml/checkpoints`: **during** the job. What happens to the first two folders if a job fails: not found | [Storage folders](https://docs.aws.amazon.com/sagemaker/latest/dg/model-train-storage-env-var-summary.html) |
| Getting the pictures | In File mode, training starts only after the whole dataset has downloaded. Download time depends on the dataset size, number of files and average file size | [Training data](https://docs.aws.amazon.com/sagemaker/latest/dg/model-access-training-data.html) |
| Cheaper Spot jobs | They can be interrupted. AWS recommends checkpoints unless a job finishes quickly. **Our code cannot resume, so this task does not use Spot** | [Spot training](https://docs.aws.amazon.com/sagemaker/latest/dg/model-managed-spot-training.html) |
| Price | **Not found:** the page showed no hourly price for these training instances. Use the prices for the chosen Region in the AWS Pricing Calculator | [Pricing](https://aws.amazon.com/sagemaker/ai/pricing/) |
| Free tier | For training, the page lists m4.xlarge or m5.xlarge hours. These have no GPU. It did not mention GPU training | Pricing page |
| Budget alerts | Data is updated up to three times a day, usually 8–12 hours apart. Costs can pass the limit before an alert arrives, so **an alert is not a spending limit** | [AWS Budgets](https://docs.aws.amazon.com/cost-management/latest/userguide/budgets-managing-costs.html) |
| GPUs and processors (EC2 pages, not SageMaker) | G5: A10G, 24 GB. G6: L4, 24 GB. For both: xlarge has 4 vCPUs, 2xlarge has 8 and 4xlarge has 16 | [G5](https://aws.amazon.com/ec2/instance-types/g5/), [G6](https://aws.amazon.com/ec2/instance-types/g6/) |
| PyTorch image | The GPU training image for SageMaker that was found has PyTorch 2.10, Python 3.13 and CUDA 13.0. Part of the page was not read. **The Legion uses PyTorch 2.15 and Python 3.12** | [Available images](https://aws.github.io/deep-learning-containers/reference/available_images/) |

## Picture loading, measured on the M5 MacBook Air

Real SOP training pictures were loaded and prepared as `runner.py` does now, but no model was trained and `test.txt` was blocked. A batch of 128 took a median of **0.14 s** (0.14–0.25 s over 12 batches), or about 1 minute per epoch of 419 batches. The laptop was on battery. Preparing 4 pictures at once took 0.06 s, but that was a timing check only, because the random edits would not be repeatable.

The Legion's rung 3 log gives a median of 312 s of training per epoch, without validation. **Picture loading was not timed there**, so this does not explain why its GPU was busy only 35% of the time on average during the rung 4 search. A cloud processor may be slower than this laptop's, so the paid test must time picture loading too.
