# Feature Specification: Rungs 1 and 2, and the frozen model package

**Feature Branch**: `task/102-baselines`

**Feature folder**: `specs/102-baselines`

**Created**: 2026-11-28

**Status**: Draft

**Input**: Phase 1.3, task 102: "Rungs 1 and 2 (`train-ladder`): frozen DINOv2 fingerprints cached once, nearest-neighbour search, and a logistic-regression probe, scored on SOP **validation** with the evaluation functions in `src/zen_glasses/evaluate/`. Configs `configs/rung1.yaml` and `configs/rung2.yaml`. Export the frozen model as `artifacts/dinov2-frozen/` with a `manifest.json` as in `docs/system.md` §3.5 (`trained_by: "pretrained"`, sha256 of the weights). Add `artifacts/` to `.gitignore` and to the hygiene test. The test split is never read (`train-tune-on-validation`). Also: `screen-audience-mirror`, `security-upload-checks`."

## In short

Rung 1 asks how well DINOv2 does with no training at all: each validation picture looks for its nearest neighbour. Rung 2 adds the simplest learned step, a linear probe on top of the frozen fingerprints. Both use the same one command as every other rung. This task also exports the untrained model as a **model package** the brain can load, with a checksum it verifies. Done means both rungs run from their configs on fake data now, and on SOP as soon as the data worker's split files exist. It also means the test split is never opened, and the package loads only when its checksum matches.

**Words used here**:
- **Leave-one-out search**: SOP's usual way to score unseen products. Each validation picture searches all the *other* validation pictures, and the answer counts as right if the nearest one shows the same product.
- **Linear probe**: one linear layer trained to name the training products from frozen fingerprints (multinomial logistic regression).
- **Model package**: a folder in `artifacts/` with the weights and a `manifest.json` (name, kind, who trained it, size, threshold, checksum, source run, date).
- **Split file**: a text file listing one picture path per line, made by the data worker (`splits/sop_v1/train.txt`, …).

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Rung 1: frozen DINOv2 plus nearest neighbour (Priority: P1)

The team lead runs `python -m zen_glasses.train --config configs/rung1.yaml`. Fingerprints of the train and validation pictures are computed once and cached. Validation Recall@1 and Recall@5 are written to the run folder with the full run record.

**Independent Test**: the same command with a fake-data rung 1 config, using the stand-in backbone.

**Acceptance Scenarios**:

1. **Given** session-layout data, **When** rung 1 runs, **Then** the train pictures are the gallery and the validation pictures the queries (as in the prototype), and Recall@1 and Recall@5 are saved.
2. **Given** split-file data (SOP), **When** rung 1 runs, **Then** validation is scored by leave-one-out search among the validation pictures, and the train pictures are not needed.
3. **Given** a second run with the same config, **When** the cache exists for the same model and the same split fingerprint, **Then** fingerprints are loaded from the cache and not recomputed. A changed split or model recomputes them.
4. **Given** any rung 1 or 2 config, **When** it runs, **Then** no file of the test split is opened (`train-tune-on-validation`).

### User Story 2 - Rung 2: linear probe on frozen fingerprints (Priority: P1)

`python -m zen_glasses.train --config configs/rung2.yaml` trains a linear probe on the cached train fingerprints and scores validation.

**Acceptance Scenarios**:

1. **Given** session-layout data (known items), **When** rung 2 runs, **Then** the probe names each validation picture, and Recall@1 and Recall@5 come from the probe's ranking of the items.
2. **Given** SOP (unseen validation products), **When** rung 2 runs, **Then** each picture's probe output (one score per training product, L2-normalised) is used as its fingerprint for leave-one-out search. The result is saved with the caveat that the probe only knows training products (training-and-data.md §2.2, rung 2 note).
3. **Given** the same seed, **When** rung 2 runs twice, **Then** the scores match within 0.5 points.

### User Story 3 - The frozen model package (Priority: P1)

`python -m zen_glasses.export --config configs/rung1.yaml` writes `artifacts/dinov2-frozen/` with the weights and `manifest.json` (`trained_by: "pretrained"`). Loading a package checks its sha256 and refuses a mismatch.

**Acceptance Scenarios**:

1. **Given** a finished rung 1 run, **When** export runs, **Then** the folder holds the weights and a manifest with name, kind, trained_by, dim, threshold, weights, weights_sha256, source_run and created_at (system.md §3.5).
2. **Given** a package whose weights were changed after export, **When** it is loaded, **Then** loading fails with a plain checksum message (`security-upload-checks`).
3. **Given** a loaded package, **When** it is asked, **Then** it returns an `Embedder` and says it is pretrained, so every screen can label it (`screen-audience-mirror`).
4. **Given** the repository, **When** anything is written to `artifacts/`, **Then** git ignores it (hygiene test).

### Edge Cases

- A split file lists a picture that does not exist: the run stops and names the first missing path.
- A split file is empty, or `val` is missing: the run stops with a plain message.
- A split-file path tries to leave the dataset folder (`../`, or an absolute path): refused (paths from files are data, not trusted).
- A product with only one validation picture has no possible right answer in leave-one-out search. Such queries are left out and counted in the run record (standard SOP practice).

## Requirements *(mandatory)*

### Requirements covered

| Requirement | Defined in | Shown to be met by |
|---|---|---|
| `train-ladder` (rungs 1 and 2) | [docs/requirements.md §13](../../docs/requirements.md#13-training-and-evaluation) | User Stories 1–2 |
| `train-tune-on-validation` | [docs/requirements.md §13](../../docs/requirements.md#13-training-and-evaluation) | US1 scenario 4; `test_train_tune_on_validation` |
| `security-upload-checks` (checksums of models) | [docs/requirements.md §15](../../docs/requirements.md#15-privacy-security-and-reliability) | US3 scenario 2; `test_security_upload_checks_package_checksum` |
| `screen-audience-mirror` (pretrained vs trained is always known) | [docs/requirements.md §11](../../docs/requirements.md#11-screens) | US3 scenario 3 (the manifest field; the page itself is task 405) |
| `repeat-run-records` | [docs/requirements.md §13](../../docs/requirements.md#13-training-and-evaluation) | US2 scenario 3 |

**Decisions relied on**: Decision 2 (DINOv2-small); Decision 11 (training in notebooks: configs point at `datasets/sop/` and `splits/sop_v1/`, which exist only where SOP was downloaded).

**Build-order step**: Phase 1.3 (task 102). The real SOP numbers wait for the data worker's Phase 2.2 split files.

### Functional Requirements

- **FR-001**: The config gains `method`: `fine_tune` (today's runner, the default), `frozen_knn` (rung 1) or `linear_probe` (rung 2). `frozen_knn` and `linear_probe` need no `training` block; `linear_probe` needs a `probe` block. The one command dispatches on `method`.
- **FR-002**: Data comes either from the session layout (as today) or from split files: `splits.train` and `splits.val` may each be a path to a split file, with `label_rule: sop_product` (the product id is the file name before its first `_`, SOP's naming). `splits.test` may be left out; when present it is only fingerprinted (the split file's own sha256), never opened as pictures.
- **FR-003**: `eval_protocol`: `gallery` (train is the gallery, val the queries) or `leave_one_out` (val searches val). The default is `gallery` for sessions and `leave_one_out` for split files. The value used is recorded.
- **FR-004**: Fingerprints are cached per model and per split fingerprint inside the run folder, and reused when both match.
- **FR-005**: Scores (Recall@1, Recall@5, number of queries, queries left out) are saved to `runs/<run>/scores.json`, and the run record is written as in task 101.
- **FR-006**: `zen_glasses.export` writes model packages; `zen_glasses.models.package` loads them (the brain may not import `export/`, system.md §2). Loading verifies the sha256 and returns an `Embedder`. The package's threshold for the frozen model is set on validation with the prototype's rule (the 5th percentile of correct answers' scores) and named in the manifest (`threshold_rule`); task 111 replaces it with the final rule.
- **FR-007**: `configs/rung1.yaml` and `configs/rung2.yaml` (SOP, DINOv2-small) and fake-data versions for tests. `artifacts/` is ignored by git, and the hygiene test checks it.

### Gaps found

- None blocking. Interpretation recorded in the plan: rung 2's retrieval on unseen SOP products uses the probe's output scores as the fingerprint (training-and-data.md says "with the probe's learned scaling"; this is the most literal reading that works for unseen products). The caveat is printed with the score.

## Success Criteria *(mandatory)*

- **SC-001**: Rungs 1 and 2 run end to end on fake data in tests, with no network, in under 1 minute in total.
- **SC-002**: A test proves the test split is never opened by rungs 1–2.
- **SC-003**: A tampered package never loads.
- **SC-004**: On SOP (when the split files exist), rung 1's frozen fingerprints are computed once, and a re-run reuses them.

## Assumptions

- The SOP pictures live in `datasets/sop/` (git-ignored) and the split files in `splits/sop_v1/`, both made by the data worker (task 201). Until then, only fake-data configs run.
- `splits/` holds only small text files and is tracked in git (system.md §3.5).
- The probe is trained in PyTorch (linear layer, cross-entropy, AdamW). That is the same model as logistic regression, and it scales to SOP's 11,318 training products, where scikit-learn would be too slow.
