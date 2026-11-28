# Feature Specification: Shared model parts and the training runner

**Feature Branch**: `task/101-model-parts`

**Feature folder**: `specs/101-model-parts`

**Created**: 2026-11-28

**Status**: Draft

**Input**: User description (Phase 1.3, task 101): "Build the shared model parts in `src/zen_glasses/models/` and the training runner in `src/zen_glasses/train/`: the `Embedder` interface from `docs/system.md` §2; backbones (ResNet-18 with random weights, and DINOv2-small through timm, `vit_small_patch14_dinov2.lvd142m`); the projection head to 128 numbers; the P × K batch sampler; loading settings from `configs/*.yaml`; and run metadata (config, seeds, git commit, library versions, device, split file hashes) written to `runs/<run>/metadata.json`. One command trains any rung: `uv run python -m zen_glasses.train --config configs/<file>.yaml`. Tests use fake data and a tiny stand-in model, never downloaded weights. Requirements: `repeat-run-records`."

## In short

Task 001 moved the prototype's training run in as it was. This task turns it into the ladder's runner: every setting comes from one config file and is checked when the file is read, the model is built from named parts (backbone, head), and every run writes a full record. That record lets anyone repeat the run and get the same score. Done means one command trains from any config, a wrong config fails at once with a plain message, and a test proves that two runs with the same seed give the same validation score.

**Words used here**:
- **Embedder**: the small interface every finished model offers: pictures in, fingerprints out. The brain will only use this.
- **Backbone**: the big pretrained (or from-scratch) image model at the bottom.
- **Projection head**: the small network on top that turns the backbone's output into 128 numbers.
- **Config check**: reading the YAML file and refusing unknown settings, wrong types, or options not built yet, before any training starts.
- **Split fingerprint**: a short code (a sha256 hash) computed from the exact list of pictures in each split. If a picture is added, removed, renamed or changes size, the code changes. (A replacement of exactly the same size at the same name is not caught; research R5 says why that is accepted.)

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Train from a config and get a full run record (Priority: P1)

The team lead runs `uv run python -m zen_glasses.train --config configs/fake.yaml`. Training runs with exactly the settings in that file. The run folder then holds `metadata.json` with the config, the seed, the git commit, the library versions, the device and a fingerprint of every split.

**Why this priority**: every ladder number must be repeatable (RULES.md §3). This record is how we prove it, and rungs 0–8 all use this runner.

**Independent Test**: run the command on fake data and open `runs/<run>/metadata.json`.

**Acceptance Scenarios**:

1. **Given** fake crops exist, **When** training runs with a config, **Then** `metadata.json` holds the config as read, the seed, the commit, the Python, torch, torchvision, timm and numpy versions, the device, and one fingerprint per split (train, val, test).
2. **Given** the same config, seed and machine, **When** training runs twice, **Then** the validation Recall@1 of the two runs differs by at most 0.5 points (`repeat-run-records`).
3. **Given** one crop is added to the train split, **When** training runs again, **Then** the train fingerprint changes and the others do not.

---

### User Story 2 - A wrong config fails at once, with a plain message (Priority: P1)

The team lead mistypes a setting (`marign: 0.2`) or picks an option that is not built yet (`miner: random`, which arrives with rung 0 in task 103). The command stops before loading any data or model, and says which setting is wrong and what is allowed.

**Why this priority**: a silently ignored setting gives a run that does not match its config. That breaks repeatability without anyone noticing.

**Independent Test**: unit tests load bad configs and check the error message.

**Acceptance Scenarios**:

1. **Given** a config with an unknown key, **When** it is loaded, **Then** loading fails and names the key.
2. **Given** a config with a value of the wrong type or outside the allowed choices, **When** it is loaded, **Then** loading fails and names the setting and the allowed choices.
3. **Given** a config asking for an option that exists in the ladder design but is not built yet, **When** it is loaded, **Then** loading fails and says it is not built yet.

---

### User Story 3 - The model is built from named parts behind the Embedder interface (Priority: P1)

Later tasks (the brain, rungs 0–8) build a model by naming its backbone (`resnet18`, `dinov2_small`, or `stand_in` for tests), how many backbone blocks to train, and the head size. Any trained or frozen model can be wrapped as an `Embedder` that takes crops and returns L2-normalised fingerprints.

**Why this priority**: rung 0 needs ResNet-18 from scratch, rung 3 needs DINOv2 with 2 blocks unfrozen, and the brain needs the `Embedder`. All of them build on these parts.

**Independent Test**: unit tests with the stand-in and ResNet-18, random weights, no network.

**Acceptance Scenarios**:

1. **Given** the backbone name `resnet18` with random weights, **When** the model is built with all of it trainable, **Then** it gives 128-number fingerprints of length 1, and no network call is made.
2. **Given** a ViT backbone (the stand-in) and "unfreeze the last 2 blocks", **When** the model is built, **Then** only those 2 blocks, the final norm and the head are trainable.
3. **Given** the head, **When** it is inspected, **Then** it is Linear → BatchNorm → ReLU → Linear to 128, as `docs/training-and-data.md` §2.1 says.
4. **Given** a list of crops (RGB pictures as arrays), **When** an `Embedder` embeds them, **Then** it returns an array of shape (number of crops, dim), each row of length 1. An empty list gives shape (0, dim).

### Edge Cases

- ResNet-18 has no transformer blocks. Asking it to unfreeze a number of blocks (other than 0) fails with a plain message; it accepts 0 (frozen) or `all`.
- `stand_in` with `pretrained: true` is refused: the stand-in exists only for tests and smoke.
- Git is not available (for example in some notebooks): the commit is recorded as `"unknown"`, and training still runs.
- The train or validation split has no crops: training stops with the message from task 001, before building a model. The test split may be empty (training never reads it); the run record then shows 0 crops for it.
- An old checkpoint from task 001's runner: it is not loadable by the new runner, and it says so plainly (no silent fallback). Old runs live only in ignored folders, so nothing tracked is lost.

## Requirements *(mandatory)*

### Requirements covered

| Requirement | Defined in | Shown to be met by |
|---|---|---|
| `repeat-run-records` | [docs/requirements.md §13 Training and evaluation](../../docs/requirements.md#13-training-and-evaluation) | User Story 1; `test_repeat_run_records` |

**Decisions relied on**:
- Decision 2 (DINOv2-small as the main backbone): `dinov2_small` maps to `vit_small_patch14_dinov2.lvd142m`. The DINOv3 switch, if quick test "Backbone" picks it, is a later one-line addition.
- Decision 11 (training runs in Kaggle or Colab): the runner must work from a fresh clone with one config, and record `"unknown"` when git is missing.

**Build-order step**: Phase 1.3 in [docs/implementation-plan.md](../../docs/implementation-plan.md#phase-13-shared-model-parts-and-the-two-baselines-rungs-1-and-2-code-tasks-101-and-102) (task 101; task 102 follows).

### Functional Requirements

- **FR-001**: An `Embedder` interface in `models/embedder.py`, as in system.md §2 (`name`, `dim`, `embed(crops) -> (n, dim)`, L2-normalised), and one implementation that wraps any trained or frozen model.
- **FR-002**: A backbone builder that knows exactly three names: `resnet18` (random weights, rung 0), `dinov2_small` (pretrained DINOv2-small, rungs 1–8) and `stand_in` (tiny, random weights, tests and smoke only). The timm names already used in task 001's configs keep working.
- **FR-003**: Trainable parts are set by one setting: a number of last blocks (ViT backbones) or `all`, or `0` for frozen.
- **FR-004**: The projection head of training-and-data.md §2.1 (Linear → BatchNorm → ReLU → Linear to the configured size, default 128), followed by L2 normalisation.
- **FR-005**: Training settings are read from one YAML file and checked: unknown keys, wrong types, values outside the allowed choices, and options not built yet are refused before training starts. The allowed options are only what exists today: loss `triplet`, miner `batch_hard`. Others are added by their own tasks.
- **FR-006**: One command, `python -m zen_glasses.train --config <file>`, trains from any valid config. The training run can also be called from Python, with an output folder chosen by the caller (so tests do not write into `runs/`).
- **FR-007**: Every run writes `metadata.json` with: the config as read, the seed, the git commit (or `"unknown"`), the Python, torch, torchvision, timm and numpy versions, the device, the start time, and one sha256 fingerprint per split.
- **FR-008**: The P × K sampler from task 001 is the one used; it does not change.
- **FR-009**: Everything that loads a model (evaluation, the video indexer, the lab app) uses the new parts; `make smoke` and all existing tests still pass unchanged.

### Gaps found

- None blocking. Noted for later tasks: the SOP split-file loader (one image path per line, Phase 2.2) and how its labels are read belong to the data worker's task 201 and to task 102. This task fingerprints whatever split lists the runner uses today (the session folders).

### Key Entities

- **Training config**: the checked settings of one run (backbone, trainable blocks, head size, loss, miner, P and K, batches per epoch, epochs, learning rates, weight decay, seed), plus the data settings task 001 already has.
- **Run record** (`metadata.json`): see FR-007.
- **Checkpoint** (`best.pt`): weights, plus everything needed to rebuild the model (backbone name, trainable blocks, head size, image size, item ids, threshold).

## Success Criteria *(mandatory)*

- **SC-001**: Two runs with the same config and seed on the same machine give validation Recall@1 within 0.5 points (checked by a test on fake data).
- **SC-002**: Every bad-config case in User Story 2 fails before any picture is read, and the message names the setting.
- **SC-003**: All tests run without network access and in under 1 minute on a laptop CPU in total. `make smoke` stays under 5 minutes.
- **SC-004**: A newcomer can tell from `metadata.json` alone which config, code version and data a run used.

## Assumptions

- Crops passed to an `Embedder` are RGB pictures as `uint8` arrays of shape (height, width, 3). The brain converts OpenCV's BGR frames before calling it.
- The config keeps task 001's data keys (`data_dir`, `run_name`, `splits`, `image_size`, `objects`, ...). Only the model and training blocks change shape. `configs/fake.yaml` and `configs/prototype.yaml` are updated to the new shape.
- No early stopping, learning-rate schedule, random miner, other losses, settings search or model export here: those are tasks 102–106.
