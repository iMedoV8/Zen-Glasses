# Feature Specification: The threshold and the finished model package

**Feature Branch**: `task/111-threshold-export` · **Feature folder**: `specs/111-threshold-export` · **Created**: 2026-11-28 · **Status**: Draft

**Input**: Phase 1.9, task 111: "Threshold and export (`train-threshold`): pick the threshold that maximises F1 for "named correctly vs not named" with precision ≥ 0.95 on validation (s3 for the stage-2 model). Export `artifacts/zen-ft/` with the weights, `manifest.json` (name, `trained_by: "us"`, size of the fingerprint, threshold, sha256, source run, validation scores) and a gallery for our trained items. Export refuses a model whose validation Recall@1 is below rung 1's. Details: `docs/training-and-data.md` §3.4."

## In short

A wrong name is worse than no name, so the glasses only say a name when the model is sure enough. This task picks that "sure enough" threshold on validation data, keeping precision at 0.95 or more. It then exports the trained model as the `zen-ft` package the brain loads, with its gallery of our items. A trained model that does worse than doing nothing (rung 1) is never exported. Done means the threshold rule and the export are tested on fake runs, and the brain can load `zen-ft` the same way as `dinov2-frozen`.

**Words used here**: *precision*, *coverage* (Phase 1.9). Also:
- **Named correctly / not named**: for each validation picture, the model's best guess is said only if its score is at least the threshold. *Precision* = right names ÷ names said. *Recall* here = right names said ÷ pictures whose best guess is right. F1 combines the two.

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Pick the threshold (Priority: P1)

**Acceptance Scenarios**:

1. **Given** validation best-guess scores and whether each guess is right, **When** the threshold is picked, **Then** among thresholds with precision ≥ 0.95 it is the one with the highest F1 (ties go to the lower threshold, so the glasses name more).
2. **Given** no threshold reaches precision 0.95, **When** picking, **Then** it refuses with a plain message (nothing is exported with a threshold that breaks the rule).
3. **Given** a picked threshold, **When** the report table is written, **Then** `threshold_table.csv` lists precision and coverage at several thresholds (every 0.05 from 0 to 1, plus the chosen one, marked) (`train-threshold`).

### User Story 2 - Export `zen-ft` (Priority: P1)

**Acceptance Scenarios**:

1. **Given** a trained run (`best.pt`) and its validation split, **When** `python -m zen_glasses.export --config C --name zen-ft --baseline runs/rung1` runs, **Then** `artifacts/zen-ft/` holds `model.safetensors` (the whole embedding model: backbone, head, LoRA if any), `manifest.json` (name, kind, `trained_by: "us"`, dim, threshold, `threshold_rule: "max_f1_precision_0.95"`, weights_sha256, source_run, validation scores, created_at), `gallery.npz` (fingerprints and item ids of our items' gallery pictures) and `threshold_table.csv`.
2. **Given** the baseline run's validation Recall@1 is higher than the trained model's on the same validation split, **When** exporting, **Then** it refuses. It also refuses when the two runs used different validation splits (their fingerprints differ).
3. **Given** the exported package, **When** `load_package` loads it, **Then** it returns an `Embedder` (dim 128) that gives the same fingerprints as the run's model, and the manifest says `trained_by: "us"`. A changed byte in the weights is refused, as for `dinov2-frozen`.

### Edge Cases

- The gallery uses only train and validation pictures (never test), as the prototype's memory galleries did.
- `--name` must be a plain folder name (letters, digits, `-`, `_`); no path separators (`security-upload-checks`: names are never paths).

## Requirements *(mandatory)*

| Requirement | Defined in | Shown to be met by |
|---|---|---|
| `train-threshold` | [docs/requirements.md §13](../../docs/requirements.md#13-training-and-evaluation) | User Stories 1–2 |
| `security-upload-checks` | [docs/requirements.md §15](../../docs/requirements.md#15-privacy-security-and-reliability) | Checksum on load; `--name` not a path |
| `screen-audience-mirror` | [docs/requirements.md §11](../../docs/requirements.md#11-screens) | `trained_by: "us"` in the manifest |

**Build-order step**: Phase 1.9 (task 111).

- **FR-001**: `evaluate/threshold.py`: `pick_threshold(scores, correct, min_precision=0.95) -> (threshold, table)`.
- **FR-002**: `export` gains a trained-model mode (`--name zen-ft`, `--baseline <rung 1 run>`). `dinov2-frozen` export stays as it is.
- **FR-003**: `models/package.py` loads both kinds: a frozen backbone (task 102) and a whole embedding model (this task), chosen by the manifest's `kind` (`"frozen_backbone"` or `"embedding_model"`). Existing `dinov2-frozen` packages keep loading. If task 102 stored the backbone name in `kind`, keep reading that form too, and write the new form with the backbone name in its own field.
- **FR-004**: The final threshold replaces the prototype rule for the trained model. The frozen package's threshold may be recomputed with the same rule by re-exporting (the export uses `pick_threshold` for both kinds from now on).

### Gaps found

None.

## Success Criteria *(mandatory)*

- **SC-001**: `pick_threshold` matches hand-computed answers on a small table, including the refusal case.
- **SC-002**: A fake run exports and reloads as `zen-ft` with identical fingerprints; tampering and the baseline refusal are tested.
