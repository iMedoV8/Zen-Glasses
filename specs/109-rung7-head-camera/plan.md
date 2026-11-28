# Implementation Plan: Rung 7, head-camera augmentation

**Branch**: `task/109-rung7-head-camera` | **Date**: 2026-11-28 | **Spec**: [spec.md](spec.md)

## In short

A head-camera transform built from torchvision v2 (`RandomResizedCrop`, `RandomRotation`, `JPEG`, `GaussianNoise`), plus two small custom steps (motion blur with an OpenCV line kernel, and low light via gamma and brightness). Add an optional extra validation set and a selection rule in the runner, a grid command, and rung 7 configs.

## Technical Context

Python 3.12; torchvision ≥ 0.29 (v2 `JPEG` and `GaussianNoise` exist), OpenCV (present). No new dependency. Tests on CPU, offline.

## Constitution Check

I–VI pass. The extra validation set is validation data (s3); test splits are refused; the selection rule is recorded.

## Privacy and security: rules touched

| Rule | Touch | Response | Test |
|---|---|---|---|
| No faces in the repository | The grid picture goes to `results/` (tracked) | The grid command takes only a crop inside the config's `data_dir` (our object dataset); the report grid is made from object crops only | `test_augment_grid_refuses_outside_data_dir` |

## Experiment integrity

| Question | Answer |
|---|---|
| Rung | 7: rung 6 winner (rung 4 setup until known) + head-camera augmentation |
| Splits | SOP train/val; extra validation = Zen Lookalikes s3. Headset clips and s4 are never read |
| Leakage | `extra_val` refuses test splits; nothing reads the headset clips |
| Seeds and config | `configs/rung7.yaml`; augmentation seeded through the global seed (`set_seed`) |
| Metrics | SOP val Recall@1, s3 Recall@1, and their mean (the selection metric) |

## Performance: targets touched

Augmentation runs on the CPU in the data path; JPEG round-trips and blur cost some time per picture. Epoch seconds are logged (task 108) for the report.

## Design decisions

1. **`train/augment.py`**: `head_camera_transform(size, params) -> v2.Compose` applied to PIL images: `RandomResizedCrop(size, scale, ratio)` → `RandomHorizontalFlip()` → `RandomApply([MotionBlur(kernel_range)], p)` → `RandomApply([LowLight(gamma_range, brightness_min)], p)` → `RandomApply([RandomRotation(degrees)], p)` → `RandomApply([JPEG(quality_range)], p)` → to tensor (float) → `RandomApply([GaussianNoise(sigma)], p)` with σ drawn from 0–max → normalise. `MotionBlur` draws an odd kernel size and an angle, builds a line kernel with OpenCV and applies `cv2.filter2D`. `LowLight` draws gamma and brightness and uses `v2.functional.adjust_gamma` and `adjust_brightness`. All random draws use `torch` RNG (seeded by `set_seed`). Default params = §2.4, with probability 0.5 per step (in the config).
2. **`train_transform(size, kind, params)`** dispatches `standard` | `head_camera`.
3. **Extra validation**: `extra_val` is listed with `list_split`-like logic on its own `data_dir`. It is scored with the shared validation scorer each epoch, and logged as `extra_val_recall_at_1`. The `selection` value picks the number used for `best.pt`, `should_stop` and `on_epoch` (the search objective).
4. **Grid**: `train/augment_grid.py` loads one crop, makes 16 seeded augmentations, and saves them with `torchvision.utils.save_image(..., nrow=4)` after un-normalising.
5. **Configs**: as spec FR-004; `fake_rung7.yaml` uses the fake session data as both main and extra validation (s3) for tests.

## Test levels used

- Unit: `test_head_camera.py` (seeded equality; output shape; each custom step stays in its range, checked by asserting the drawn parameters; `standard` is unchanged); config-check additions (`head_camera` accepted now; `augment_params` keys; `extra_val`; `selection`; the old "head_camera not built yet" row, if present, changes to an unknown name such as `fisheye`, the only allowed edit of an existing test).
- Pipeline: `test_rung7_fake.py` (head-camera training with an extra validation set; `log.csv` has the extra column; `selection: mean` chooses by the mean, checked with a monkeypatched scorer); `test_augment_grid.py` (writes the PNG; refuses outside `data_dir`).

## Project Structure

```text
src/zen_glasses/train/augment.py, train/augment_grid.py
src/zen_glasses/common.py           # train_transform dispatch; config check
src/zen_glasses/train/runner.py     # extra_val, selection
configs/rung7.yaml, configs/fake_rung7.yaml
tests/unit/test_head_camera.py; tests/pipeline/test_rung7_fake.py, test_augment_grid.py
```
