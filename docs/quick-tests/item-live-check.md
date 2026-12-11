# Quick test "Item live check"

> **In short.** A first live check of the item part of the app with the laptop camera: the item detector, two item models and the face models all running together. With one taught bottle and one untaught lookalike bottle, **neither model ever named the wrong bottle** in the fair run. Our rung 4 model scored the taught bottle about 0.6 and the other bottle about 0.2, a clear gap, but its cutoff (0.681, chosen on catalogue photos) was **too strict for this camera**, so it named the taught bottle in only 2 of 151 still pictures. The pretrained model named it in 104 of 135. A whole picture took about **65 ms** (about 15 pictures a second). This is a check of the app, **not a reported result**: one pair of bottles, one camera, one person.
>
> **Who reads it:** the team lead, before choosing item cutoffs for the demo and when rung 5's winner replaces rung 4.

## What was tested

| Part | Model | Trained by |
|---|---|---|
| Item detector | YOLO-World `yolov8s-worldv2`, word "bottle" | Pretrained |
| Item model "trained" | AWS rung 4, seed 0 (`best.pt` SHA-256 `ff5864a2…`): DINOv3-small with its last 2 blocks and a 128-number head trained on SOP with the triplet loss | **Us** |
| Item model "untrained" | DINOv3-small frozen (rung 1 package `dinov3-frozen`) | Pretrained |
| Faces | YuNet `2026may` and SFace `2021dec` | Pretrained |

**Packaging rung 4 for the app** (approved by the team lead, 2 December 2026): `python -m zen_glasses.export` with a temporary copy of `configs/rung4_tuned.yaml` (run name `rung4_tuned-seed0`), `--name zen-rung4-seed0 --baseline runs/rung1`. It chose the cutoff on the **validation** pictures only, with the existing rule (best F1 with precision at least 0.95), giving **0.681**. A wrapper refused to open any file ending in `test.txt`; the test lists were never opened. It took 39 seconds and at most 0.9 GB of memory on the laptop. The package is in the git-ignored `artifacts/` folder.

## How it was measured

`scripts/item_live_check.py` runs the app's own `PerceptionPipeline`. Teaching uses the real rules (10 clear pictures within 10 seconds, the bottle nearest the centre) and saves the same 10 pictures for both item models. Then the same three tests run with our model and then with the pretrained one: the taught bottle held still, the taught bottle moved near and far, and the other bottle alone. Each test gives 3 seconds to swap bottles (not counted) and measures for 15 seconds. **It saves nothing** and forgets everything when it closes. Setup: M5 MacBook Air, 16 GB, built-in camera at 1280 × 720, Apple GPU (MPS), normal room light.

## Results (the fair run)

"Named" counts pictures where the detector found a bottle and the model gave it the name "Item A". The scores are each picture's best item score.

| Model (cutoff) | Test | Named | Score: 10th percentile / median / 90th percentile | At or above the cutoff |
|---|---|---|---|---|
| Ours, rung 4 (0.681) | Taught bottle, still | 2 of 151 | 0.59 / 0.64 / 0.68 | 16 of 151 |
| Ours, rung 4 (0.681) | Taught bottle, moving | 3 of 130 | 0.51 / 0.59 / 0.66 | 7 of 130 |
| Ours, rung 4 (0.681) | Other bottle | **0 of 146** | 0.16 / 0.20 / 0.24 | 0 of 146 |
| Pretrained (0.827) | Taught bottle, still | 104 of 135 | 0.85 / 0.90 / 0.92 | 125 of 135 |
| Pretrained (0.827) | Taught bottle, moving | 107 of 140 | 0.82 / 0.89 / 0.92 | 124 of 140 |
| Pretrained (0.827) | Other bottle | **0 of 62** | 0.41 / 0.44 / 0.49 | 0 of 62 |

"Named" can be lower than "at or above the cutoff" because a name appears only after 3 matching pictures in a row.

**Earlier runs the same day** had timing mistakes (bottles were swapped without a pause, so the "other bottle" counts include pictures with the taught bottle still in view). They are not used. In those runs (and one run where only the "moving" test was used for our model), our model named the taught bottle in 23% to 49% of pictures, and the pretrained model in 41% to 90%.

| Time per picture with everything on (fair run) | Median | 95th percentile |
|---|---|---|
| Whole picture, when the detector ran | 65 ms | 70 ms |
| Item detector | 36 ms | 37 ms |
| Item model, one call | 19 ms | 24 ms |
| Faces | 8 ms | 10 ms |

## What this means

- **Both models told the two bottles apart.** Our model's gap between the taught and the other bottle was about 0.4; the pretrained model's was about 0.45. One pair of bottles cannot show which model is better.
- **Our model's cutoff is too strict for live use.** Its validation cutoff was chosen on SOP catalogue photos, where products are hard lookalikes. On this camera, the taught bottle scored just below it. A live cutoff should be chosen from our own recordings of many items, not from this one test. **No cutoff was changed.**
- **Speed is fine:** about 15 pictures a second against the target of 4, with the detector, an item model and faces all running.

## Not tested yet

- More items and more lookalike pairs, other kinds of item, other rooms and light.
- Rung 5's winner (it replaces rung 4 here when it exists).
- The full app path (teaching through `POST /api/enrolments`, saving to the database) and the phone camera in the headset.
