# Quick test "Backbone"

> **In short.** Is DINOv3-small a better starting point than DINOv2-small for telling products apart? Yes. Both used frozen (pretrained by Meta, not trained by us), with nearest-neighbour search on SOP **validation**, DINOv3-small gets Recall@1 **0.762** against **0.703** for DINOv2-small: **+5.9 points, 95% interval +5.0 to +6.8**. The whole interval is above zero, so [Decision 2](../design.md#decisions) (DINOv3-small for rungs 1–8) stands. The test set was not touched.
>
> **Who reads it:** the team lead, and the report's training chapter (both rows go in the report).

## Question

[Decision 2](../design.md#decisions) chose DINOv3-small before this test ran. Does it actually beat DINOv2-small on our kind of task, recognising a product among many similar ones? ([training and data §2.5](../training-and-data.md#25-quick-test-backbone))

## What was done

- **Rung 1 run twice**, once per backbone, with the same settings: `configs/rung1.yaml` (DINOv3-small) and `configs/rung1_dinov2.yaml` (DINOv2-small). Both frozen, picture size 224, the CLS token as the fingerprint.
- **Data:** SOP validation, `splits/sop_v1/val.txt`: 5,896 pictures of 1,131 products. Each picture searches all the others; it counts as right when its most similar other picture shows the same product (leave-one-out Recall@1). No picture was left out (every product has at least 2).
- **Interval:** a paired bootstrap over **products**, 10,000 resamples with seed 0. Each resample draws 1,131 products with replacement and recomputes both scores on the same draw, so the interval is for the difference between the backbones. Products, not single pictures, are resampled, because pictures of one product are not independent.
- **Machine:** M5 MacBook Air (MPS), PyTorch 2.15.0, timm 1.0.31; commit `85cae35`; 28 November 2026. Each rung 1 run took about 45 seconds.
- The comparison script is throwaway and not in the repository; its steps are exactly the ones above, on the fingerprints each run caches in `runs/<run>/cache/`.

## Results

| Backbone (pretrained, frozen) | Recall@1 | 95% interval | Recall@5 |
|---|---|---|---|
| DINOv3-small (`vit_small_patch16_dinov3.lvd1689m`) | **0.762** | 0.746 – 0.778 | 0.860 |
| DINOv2-small (`vit_small_patch14_dinov2.lvd142m`) | 0.703 | 0.686 – 0.720 | 0.807 |
| **Difference** | **+0.059** | **+0.050 – +0.068** | +0.053 |

Picture by picture: 4,009 are right with both, 484 only with DINOv3-small, 136 only with DINOv2-small, and 1,267 with neither. In none of the 10,000 resamples was DINOv2-small as good or better.

## What it means for the plan

- Decision 2 stands: rungs 1–8 start from DINOv3-small. The DINOv2-small row stays in the report as the comparison.
- Rung 1 (frozen DINOv3-small, 0.762) is the bar every trained rung must beat on the same validation split. About 1 in 4 validation pictures is still wrong, so there is room for training to help.
- DINOv3-small is also the faster of the two on the laptop ([quick test "Training time"](training-time.md)).
- Not measured here: the test set (scored once, at the end) and our own lookalike items (quick test "Lookalike difficulty", after recording).
