# Implementation Plan: The threshold and the finished model package

**Branch**: `task/111-threshold-export` | **Date**: 2026-11-28 | **Spec**: [spec.md](spec.md)

## In short

A pure threshold function with a table, a trained-model export mode that refuses weak models, and a loader that handles both package kinds. All are tested on fake runs, offline.

## Technical Context

Python 3.12; torch, safetensors, numpy (present). No new dependency.

## Constitution Check

I–VI pass. The threshold is chosen on validation only; the baseline check enforces the ladder's honesty; the manifest labels pretrained vs trained.

## Privacy and security: rules touched

| Rule | Touch | Response | Test |
|---|---|---|---|
| Downloads and licences: checksums | The brain loads `zen-ft` | sha256 checked before loading (as task 102) | `test_security_upload_checks_zen_ft_checksum` |
| Names are never paths | `--name` | Regex `^[A-Za-z0-9_-]+$`; refused otherwise | `test_export_name_is_not_a_path` |
| Strangers stay unknown / store little | `gallery.npz` | Only our item crops from train and validation (no test, no faces in this task) | Code review |

## Experiment integrity

| Question | Answer |
|---|---|
| Threshold data | Validation only: s3 for the stage-2 model; SOP validation for the generic model |
| Baseline check | Refuse export if rung 1's validation Recall@1 (same split fingerprint) is higher |
| Metrics | Precision and coverage at thresholds 0.00, 0.05, …, 1.00 and the chosen one |

## Performance: targets touched

None.

## Design decisions

1. **`pick_threshold(scores, correct, min_precision)`**: candidates are the sorted unique scores (plus the 0.05 grid). For each threshold t: named = score ≥ t; precision = mean(correct[named]) (undefined → skip); recall = sum(correct & named) / max(1, sum(correct)); F1 = 2PR / (P + R). Keep precision ≥ min; choose the max F1, with ties going to the lowest t. If none qualifies, raise `ValueError`. Return `(t, rows)` with rows `{threshold, precision, coverage, f1, chosen}` for the grid plus t.
2. **Validation guesses for the threshold**: from the run's best model on its validation split, with the run's own protocol (gallery: best item score and correctness; leave-one-out: nearest-neighbour similarity and correctness), using the shared validation scorer's internals (expose a function that returns per-query best score and correctness).
3. **Export trained**: `export_trained(cfg, name, baseline_run)`. Load `best.pt` → model; compute guesses → `pick_threshold`; compare against `baseline_run/scores.json`'s `recall_at_1` and its `metadata.json` val fingerprint; write `model.safetensors` (the full `EmbeddingModel` state dict), `manifest.json` (`kind: "embedding_model"`, `backbone`, `embed_dim`, `unfreeze_blocks`, `lora`, `image_size`, …), `gallery.npz` (gallery protocol only: train and val crops' fingerprints and item ids; for leave-one-out SOP models, no item gallery is written and the manifest says so), and `threshold_table.csv`.
4. **Loader**: `load_package` branches on `kind`: `"frozen_backbone"` (and task 102's legacy form, where `kind` held the backbone name) or `"embedding_model"`. It returns `(TorchEmbedder, manifest)`, plus the gallery when present (`manifest["gallery"]`).
5. **Frozen export uses the same rule**: `export_frozen` switches to `pick_threshold` (`threshold_rule: "max_f1_precision_0.95"`); existing frozen packages still load.

## Test levels used

- Unit: `test_pick_threshold.py` (hand-made table: the chosen threshold, the tie rule, refusal when precision never reaches 0.95, the grid rows); `test_export_name_is_not_a_path`.
- Pipeline: `test_zen_ft_export.py`: a short fake run → export `zen-ft` to `tmp_path` → `load_package` gives identical fingerprints to the run's model; `trained_by == "us"`; a tampered weights byte is refused (`test_security_upload_checks_zen_ft_checksum`); a baseline run with higher Recall@1 is refused; a baseline with a different val fingerprint is refused; a task-102-style frozen package still loads.

## Project Structure

```text
src/zen_glasses/evaluate/threshold.py
src/zen_glasses/export/package.py, export/__main__.py   # export_trained, --name, --baseline
src/zen_glasses/models/package.py                       # both kinds
src/zen_glasses/train/frozen.py or validation module    # per-query best score + correctness
tests/unit/test_pick_threshold.py; tests/pipeline/test_zen_ft_export.py
```
