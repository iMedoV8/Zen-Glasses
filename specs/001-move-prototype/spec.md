# Feature Specification: Move the prototype in

**Feature Branch**: `task/001-move-prototype`

**Feature folder**: `specs/001-move-prototype`

**Created**: 2026-11-27

**Status**: Draft

**Input**: User description: "Move the prototype from `../Ai project ideas/` into this repository, following the package layout in `docs/system.md` §2. Move only what the prototype already has: data preparation and cropping, the triplet model, training, evaluation (baselines A and B), the memory functions, the "watch it learn" animation, `scripts/make_fake_data.py` and the Streamlit lab app at `app/app.py`. Add its dependencies to `pyproject.toml` with uv, and check each one's licence. Add unit tests for the P × K sampler, the triplet loss, Recall@K and the memory functions. Add `make smoke`: the fake-data pipeline (make fake data → crop without the detector → train → evaluate) on CPU in under 5 minutes, without downloading large weights; add it to `checks.yml`. Do not copy weights, data, runs or results. Update the "Package layout" row in AGENTS.md to "Decided". Requirements: `data-fake-set`, `privacy-nothing-in-git`."

## In short

The earlier prototype ("Find My Stuff") already trains a model that tells lookalike items apart, but it lives outside this repository and has no tests. This task moves its code here, into the agreed folders, with tests, and adds one command (`make smoke`) that runs the whole training pipeline on fake pictures in a few minutes on every pull request. Done means a teammate can clone the repository, run `make smoke`, and watch fake data being made, cut out, trained on and scored, with nothing personal or heavy in git.

**Words used here**:
- **Prototype**: the earlier working version in the sibling folder `../Ai project ideas/`.
- **Stand-in backbone**: a very small model with random starting weights, used only by the smoke test and the unit tests so that nothing large is downloaded. Its scores mean nothing; it only proves that the pipeline runs.
- **Baseline A / B**: the prototype's two comparisons. A is the pretrained model with no training (nearest match). B is pretrained features plus a simple logistic-regression classifier.
- **Centre crop**: cutting the middle square of a picture instead of asking the object detector where the item is.
- **Licence check**: reading each new library's licence and writing it down before we depend on it.

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Run the whole pipeline on fake data with one command (Priority: P1)

A teammate who has just cloned the repository runs `make smoke`. It makes a small fake dataset, cuts out the items with centre crops, trains a few short epochs and prints the scores for the trained model and both baselines, all on a normal laptop CPU, in under 5 minutes, without downloading model weights.

**Why this priority**: Every later training task (rungs 0–8) is built on this pipeline, and Phase 0 part D ("everyone runs the training once") needs it. Without it nobody can check that training still works.

**Independent Test**: On a fresh clone, run `make setup` and then `make smoke`; it finishes without errors and writes a run folder with the config, the metadata and a score table.

**Acceptance Scenarios**:

1. **Given** a fresh clone with only `make setup` run, **When** the teammate runs `make smoke`, **Then** fake pictures are made, cropped, trained on and evaluated, and a score table is printed, in under 5 minutes on CPU.
2. **Given** the smoke run finished, **When** the teammate opens the run folder, **Then** it holds the settings used, the random seed, the git commit and the scores, and its results are labelled as coming from the stand-in backbone.
3. **Given** no internet connection after `make setup`, **When** `make smoke` runs, **Then** it still completes (no model weights are downloaded).
4. **Given** a pull request, **When** CI runs, **Then** the smoke test runs and a failure blocks the merge.

---

### User Story 2 - The moved code is checked by unit tests (Priority: P1)

The team lead changes the training code later and wants quick proof that the core pieces still behave. Unit tests check the P × K batch sampler, the triplet loss, Recall@K and the memory functions ("last seen"), and they run in `make check`.

**Why this priority**: The prototype had no tests. The tests-first rule applies from now on, and the next tasks will change exactly these pieces.

**Independent Test**: `make check` runs the new tests and they pass. Breaking any one of the four pieces makes its test fail.

**Acceptance Scenarios**:

1. **Given** a list of labelled crops, **When** the sampler makes a batch with P items and K pictures each, **Then** the batch has exactly P different items with K pictures of each, and the same seed gives the same batches.
2. **Given** a tiny hand-made batch of fingerprints, **When** the triplet loss is computed, **Then** it is zero when every item is far from every other item (more than the margin), and above zero when a lookalike is closer than the item's own pictures.
3. **Given** hand-made scores and true answers, **When** Recall@1 and Recall@5 are computed, **Then** they equal the share worked out by hand.
4. **Given** a list of sightings, **When** "last seen" is asked for an item, **Then** it returns the latest sighting (the most confident one if several share that moment), and "nothing" for an item never seen.

---

### User Story 3 - The lab app, the animation and the real-data path still work (Priority: P2)

After the move, the team lead can still open the Streamlit lab app on a trained run, make the "watch it learn" animation, and run the same commands on real recordings with the real pretrained backbone (DINOv2-small) and the YOLO-World detector. Pretrained parts are labelled as pretrained.

**Why this priority**: Everything the prototype could do must still be possible (nothing is lost in the move), but the smoke test and the unit tests are what prove the move day to day.

**Independent Test**: After `make smoke`, the animation command writes its output file from the smoke run, and the lab app starts and shows its page for the smoke run.

**Acceptance Scenarios**:

1. **Given** a finished smoke run, **When** the animation command runs on it, **Then** it writes the animation file into that run's folder.
2. **Given** a finished smoke run, **When** the lab app is started with the fake config, **Then** the page loads without errors, and the untrained model is labelled as pretrained or as the stand-in.
3. **Given** the real config, **When** training is started, **Then** it uses the pretrained DINOv2-small backbone, exactly as the prototype did (this is not run in CI).

---

### Edge Cases

- `make smoke` is run twice in a row: the second run replaces the fake data and makes a new run folder without failing, and it never touches the real `data/` folder.
- An item has fewer than K pictures: the sampler still makes a batch by repeating pictures, as the prototype did.
- An item has no gallery pictures: its score is the lowest possible, so it is never chosen.
- The detector is only loaded when detection is asked for. Smoke and the tests never load it, so they never download its weights.
- Evaluation is asked for without naming a split: it scores the **validation** session, never the test session. Scoring the test session needs an explicit choice (test sets are used once).
- Smoke runs never overwrite the tracked result tables in `results/`. Their scores go into the run folder.
- Someone tries to commit weights, data, runs, results, recordings or a `.env` file: the hygiene test and `.gitignore` stop it.

## Requirements *(mandatory)*

### Requirements covered

| Requirement | Defined in | Shown to be met by |
|---|---|---|
| `data-fake-set` | [docs/requirements.md §12 Data](../../docs/requirements.md#12-data) | User Story 1; `make smoke` runs in CI |
| `privacy-nothing-in-git` | [docs/requirements.md §15 Privacy, security and reliability](../../docs/requirements.md#15-privacy-security-and-reliability) | Edge cases; `tests/test_repo_hygiene.py` and `make security` still pass with the new folders |

**Decisions relied on**:
- Decision 2 (DINOv2-small as the main backbone): the real config keeps the prototype's pretrained DINOv2-small; only smoke and the tests use the stand-in.
- Decision 11 (training runs in Kaggle or Colab): the pipeline must run from a fresh clone with one config, so it can run in a notebook later.
- Decision 16 (plain pages served by the brain; Streamlit lab app for training only): `app/app.py` stays a lab app and is not a product screen.

**Build-order step**: Phase 1.2 in [docs/implementation-plan.md](../../docs/implementation-plan.md#phase-12-move-the-prototype-in-code-task-001) (task 001). Milestone: docs approved, then stage 3 can start.

### Functional Requirements

- **FR-001**: The prototype's code is placed in the folders of [docs/system.md §2](../../docs/system.md#2-code-folders) and imported as one package. The folder rules there hold: in particular, `memory` never loads models, so the prototype's video indexer goes with perception, and only the "last seen" logic goes in `memory`.
- **FR-002**: Only what the prototype already has is moved: fake-data generator, cropping (detector and centre crop), triplet model and loss, training, evaluation with baselines A and B, memory functions, "watch it learn" animation, lab app. No new features.
- **FR-003**: The one addition is a configurable backbone choice (the pretrained DINOv2-small, or the stand-in with random weights), because smoke must not download weights. The stand-in is used for both the trained model and the baselines in smoke, and its outputs are labelled "stand-in".
- **FR-004**: `make smoke` runs fake data → centre crop → train → evaluate on CPU in under 5 minutes, with no weight download, and runs in CI on every pull request.
- **FR-005**: Every training run writes, next to its outputs, the settings used, the seed and the git commit (repeatable runs).
- **FR-006**: Unit tests cover the P × K sampler, the triplet loss, Recall@K and "last seen"; each is seen failing before its code is moved in.
- **FR-007**: Every new dependency is added through uv with its licence written down. Any licence that is not a permissive one is flagged to the team lead in the pull request.
- **FR-008**: No weights, datasets, runs, results, recordings or keys from the prototype folder are copied. The ignore rules and the hygiene test cover every new output folder.
- **FR-009**: The "Package layout" row in AGENTS.md says "Decided", and the README or docs give the commands to run the pipeline, the animation and the lab app.

### Gaps found

- None blocking. One point for the team lead to note in the pull request: the YOLO-World detector library (`ultralytics`) is licensed AGPL-3.0, a copyleft licence. YOLO-World is already Decided in AGENTS.md, so this task only records the licence; it does not change the choice.

### Key Entities

- **Crop**: one cut-out picture of one item, with its item id and session.
- **Run folder**: the outputs of one training run: settings, seed, commit, best checkpoint, scores and curves.
- **Sighting**: a moment in a video when an item was recognised above the "not sure" threshold, with time and score.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: On a fresh clone, `make setup` then `make smoke` finishes in under 5 minutes on a laptop CPU, with no model download.
- **SC-002**: The pull request's CI is green, including the smoke test, the unit tests, lint and the secret scan.
- **SC-003**: All four core pieces (sampler, triplet loss, Recall@K, "last seen") have tests, and each test fails when its piece is deliberately broken.
- **SC-004**: The repository holds no file over 1 MB from the prototype folder, and no weights, data, runs or results.
- **SC-005**: Each of the other two teammates can run `make smoke` on their own computer (checked after merge, Phase 1.2 "Done when").

## Assumptions

- The prototype folder is not a git repository; we copy its current files as they are now.
- The prototype's `docs/` (old engineering documents) are not moved; the active documents here win.
- The prototype's real config (`config.yaml`) moves into `configs/` with the item list from the prototype. The fake config is a fixed, committed file (`configs/fake.yaml`); the fake-data script no longer writes a config (research R5).
- Torch is installed from the CPU-only wheels in CI, to keep the install small. Local Macs use the normal wheels (MPS works).
- "Large weights" means any model download. Smoke and the tests use only randomly initialised models.
