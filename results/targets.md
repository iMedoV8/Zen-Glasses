# Targets for the final test (written before any test score)

> **In short.** These are the scores we hope for, written and committed **before** any test set is scored, so the git history shows the targets came first ([training and data §8](../docs/training-and-data.md#8-how-we-measure-fairly)). The report says, for each target, whether it was met and by how much it was missed if not. Every number below comes from our earlier predictions or from **validation** scores only; no test score had been opened when this file was written (11 December 2026).

## What is tested, once each

| Rung | Final model | Seeds | Trained by |
|---|---|---|---|
| 0 | ResNet-18 from random weights | 0 | us (Legion) |
| 1 | DINOv3-small, frozen, nearest neighbour | — | pretrained, not trained by us |
| 2 | Linear probe on frozen DINOv3-small | — | pretrained backbone; probe trained by us |
| 3 | Last 2 blocks fine-tuned, random triplets | 0 | us (Legion) |
| 4 | + batch-hard mining | 0, 1, 2 | us (AWS) |
| 5 | Triplet loss (winner of 5 losses) | 0, 1, 2 | us (AWS) |
| 6 | Last 2 blocks, blended 50% with the original weights | 0, 1, 2 | us (AWS) |
| 7 | + background swap and lamp colours (not blended) | 0, 1, 2 | us (Legion) |
| 8 | + stage 2 on CORe50's 7 training sessions | 0, 1, 2 | us (Legion) |

Test sets: **SOP test** (60,502 pictures of 11,316 products never seen), **CORe50 test sessions 3, 7 and 10** (the 50 objects in places never used; gallery = the teaching pictures), **PODS** (70 household objects never seen; gallery = 3 teaching pictures each; 4 query groups). Rungs 0 and 3 have seed 0 only, and the report says so. The headset clips were never recorded, so every headset target is **not measured**.

**The app's model is chosen now, on validation, not by the test:** rung 8 seed 0, by the average rule (validation average 0.888, against rung 7's 0.840). The test only reports how good it is.

## Targets

Scores are Recall@1 (how often the closest result is the right item), mean of the seeds where there are three. "Points" means percentage points.

### Predictions written before training (from the docs)

| # | Target | Compared on |
|---|---|---|
| 1 | Rung 3 beats rung 1 | SOP test |
| 2 | Batch-hard mining beats random mining: rung 4 beats rung 3 | SOP test |
| 3 | Pretraining matters: rung 3 beats rung 0 | SOP test |
| 4 | Rung 7 narrows the gap between SOP and moved items, compared with rung 6's final model: (SOP test − CORe50 test) is smaller for rung 7 than for rung 6 | SOP test, CORe50 test |
| 5 | Rung 8 gains **5 points or more** on CORe50 test over rung 7 | CORe50 test |
| 6 | Rung 8 loses **2 points or less** on SOP test against rung 7 (on validation it lost 5.4 points, so we expect to miss this one) | SOP test |
| 7 | Rung 7 narrows the clean–headset gap | **Not measured** (no headset clips) |

### Targets for the app's model (rung 8)

| # | Target | Why this number |
|---|---|---|
| 8 | CORe50 test: **0.90 or more** | Validation on the check session was 0.96; new places may be a little harder |
| 9 | PODS, all 4 groups together: **0.60 or more** | Household objects it never saw, with only 3 teaching pictures; our own guess, not from the PODS paper |
| 10 | PODS, normal view (`in_distribution`): **0.75 or more** | The easiest PODS group |
| 11 | SOP test: **0.75 or more** | Validation was 0.82; SOP test has about ten times more products to confuse it with |

## How a result is judged

- A difference between two rungs counts only if the 95% interval over products (the one that decides) does not include 0; otherwise we write "no clear difference".
- Every model is scored once per test set; the record is `results/test_set_uses.csv`.
- Missed targets are reported as missed, with the size of the miss. Nothing is re-run after the test.
