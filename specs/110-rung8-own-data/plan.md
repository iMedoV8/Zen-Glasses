# Implementation Plan: Rung 8, stage 2 on our own items

**Branch**: `task/110-rung8-own-data` | **Date**: 2026-11-28 | **Spec**: [spec.md](spec.md)

## In short

Three runner and search additions, `init_from`, a leave-one-session-out mode, and optional `objects`, plus the rung 8 configs. The forgetting check reuses task 109's extra validation set with SOP validation as that set.

## Technical Context

Python 3.12; no new dependency; tests on CPU, offline, fake data in `tmp_path`.

## Constitution Check

I–VI pass. s4 is the untouched test session (tested). Forgetting is reported, not hidden.

## Privacy and security: rules touched

Hostile model file: `init_from` loads with `weights_only=True` through `load_trained`. Our recordings stay in `datasets/` (git-ignored).

## Experiment integrity

| Question | Answer |
|---|---|
| Rung | 8: stage 2 on Zen Lookalikes s1–s2 from rung 7's best checkpoint |
| Splits | By session: s1, s2 train; s3 val; s4 test (never read). LOSO over s1, s2, s3 for settings |
| Leakage | s4 refused in train/val/LOSO and never opened (test) |
| Seeds and config | `configs/rung8.yaml`; seeds 0–2 for the final run (task 106) |
| Metrics | s3 Recall@1 (main); SOP val Recall@1 before and after (forgetting) |

## Performance: targets touched

None measurable here.

## Design decisions

1. **`init_from`**: resolve to `best.pt` (a folder path means `<folder>/best.pt`). `load_trained` rebuilds the model and the runner checks backbone name, `embed_dim`, `unfreeze_blocks` and `lora` against the config (refuses on mismatch). The run record gains `init_from` and `init_from_sha256`. The item list of the new data may differ from the checkpoint's (new classes); only the embedding model is reused.
2. **Before/after**: epoch 0 is already scored before training (task 001's loop). `scores.json` gains `extra_val_before` (epoch 0) and `extra_val_after` (best epoch).
3. **LOSO**: in `train/search.py`, `mode == "loso"`: for each session `h` in `search.loso_sessions`, run `train` with `crops_override` train = the other sessions' crops and val = `h`'s crops. Write `loso.json` (`folds: [{held_out, recall_at_1, run_dir}]`, `mean`, `std`). Refuse if any LOSO session is listed in `splits.test`.
4. **Optional objects**: in `load_config` / `list_crops`, no `objects` key means `objects_by_id` is built from the item folders found, and `check_config` accepts it for session layout. Prompts are absent then, so the video indexer refuses a config without `objects` (it needs prompts).

## Test levels used

- Unit: config-check additions (`init_from` a string; `loso_sessions` list of strings not in test; `objects` optional for sessions).
- Pipeline: `test_rung8_fake.py`: train a short fake run, then a second run with `init_from` = the first: epoch 0's val Recall@1 equals the first run's best within 1e-6, `metadata.json` has `init_from_sha256`, a size mismatch is refused; `extra_val` before/after present in `scores.json`. `test_loso_mode.py`: 3 folds, `loso.json` written, and opening any s4 picture raises.

## Project Structure

```text
src/zen_glasses/train/runner.py, src/zen_glasses/train/search.py, src/zen_glasses/common.py
src/zen_glasses/perception/video_memory.py    # refuses a config without objects (needs prompts)
configs/rung8.yaml, configs/fake_rung8.yaml
tests/pipeline/test_rung8_fake.py, test_loso_mode.py
```
