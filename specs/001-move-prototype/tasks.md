---

description: "Task list for task 001: move the prototype in"
---

# Tasks: Move the prototype in

**Input**: Design documents from `specs/001-move-prototype/`

**Prerequisites**: [plan.md](plan.md), [spec.md](spec.md), [research.md](research.md), [data-model.md](data-model.md), [contracts/cli.md](contracts/cli.md), [quickstart.md](quickstart.md)

**Tests**: Tests are MANDATORY and come first (constitution, principle II). Each test is seen to FAIL before the code it checks is moved in. Never drop, weaken or skip a test. The four core-piece tests check no single requirement tag, so they are named after what they check. The pipeline test is named after `data-fake-set`.

**Source of the prototype**: `../Ai project ideas/` (absolute: `/Users/imedo/Projects/Ai project ideas/`). Copy only `.py` files, `app/app.py` and the two YAML configs. **Never** copy `weights/`, `runs/`, `data/`, `data_fake/`, `results/`, `docs/`, `*.pt` or `uv.lock`.

## Format: `[ID] [P?] [Story] Description`

How to read a task line: `T001` is the task's number in this list; `[P]` means it can run at the same time as other `[P]` tasks (different files, no waiting); `[US1]` means it belongs to user story 1 of the spec.

---

## Phase 1: Setup

**Purpose**: an installable package with the prototype's dependencies.

- [x] T001 In `pyproject.toml`: switch to `package = true` with a hatchling build of `src/zen_glasses`; add the explicit `pytorch-cpu` index (`https://download.pytorch.org/whl/cpu`) used for `torch` and `torchvision` only when `sys_platform == 'linux'` (research R7); then `uv add` the prototype's dependencies (torch, torchvision, timm, ultralytics, opencv-python, numpy, pandas, scikit-learn, matplotlib, pillow, pyyaml, streamlit, and `clip @ git+https://github.com/ultralytics/CLIP.git`), regenerating `uv.lock`. Keep the existing dev group and ruff and pytest settings.
- [x] T002 Create the empty package folders with `__init__.py` files: `src/zen_glasses/`, `data/`, `models/`, `train/`, `evaluate/`, `perception/`, `memory/`, plus `tests/unit/__init__.py` and `tests/pipeline/__init__.py` only if pytest needs them for name clashes. Do not create folders for later tasks (`export/`, `api/`, …).
- [x] T003 Confirm each new dependency's licence from its installed metadata and write the table into `specs/001-move-prototype/research.md` §R6, correcting any expected value that is wrong. Flag `ultralytics` (AGPL-3.0).

**Checkpoint**: `uv sync --locked` works and `uv run python -c "import zen_glasses"` succeeds.

---

## Phase 2: Foundational

**Purpose**: the shared helpers and configs that every story uses.

- [x] T004 Move the prototype's `src/common.py` to `src/zen_glasses/common.py`, keeping its logic: `ROOT` now points to the repository root (three levels up), and `load_config` resolves `configs/…` paths against `ROOT`. `recall_at_k` does **not** go here (T012). `pick_device()` honours `ZEN_DEVICE` (research R10). Also change `.gitignore` rule `data/` to `/data/` (research R9) and check with `git check-ignore -v --no-index src/zen_glasses/data/sampler.py` that it is no longer ignored.
- [x] T005 [P] Add `configs/prototype.yaml` (the prototype's `config.yaml`) and `configs/fake.yaml` (the prototype's `config.fake.yaml`, without the "auto-generated" line), both with the `backbone:` block of data-model.md. The real config uses `name: vit_small_patch14_dinov2.lvd142m`, `pretrained: true`. The fake config uses `name: vit_tiny_patch16_224`, `pretrained: false`, `image_size: 64`, and epochs and batches small enough for the smoke run to finish in under 5 minutes on CPU (research R3, R5).

**Checkpoint**: `load_config("configs/fake.yaml")` returns a dict with `run_dir` under `runs/fake`.

---

## Phase 3: User Story 2 — the core pieces are checked by unit tests (Priority: P1)

**Goal**: the P × K sampler, the triplet loss, Recall@K and "last seen" live in their new folders, with tests.

**Independent test**: `uv run pytest tests/unit` passes; breaking any piece makes its test fail.

### Tests first (write them, run them, see them FAIL)

- [x] T006 [P] [US2] `tests/unit/test_sampler.py`: `pk_batches` from `zen_glasses.data.sampler` gives exactly P distinct object ids with K crops each; the same seed (`random.Random(0)`) gives the same batches; an object with fewer than K crops is still filled by repetition.
- [x] T007 [P] [US2] `tests/unit/test_triplet_loss.py`: `batch_hard_triplet_loss` from `zen_glasses.models.losses` is 0 on hand-made fingerprints where every item's pictures are identical and items are orthogonal (margin 0.2); it is above 0 when a lookalike is closer than the item's own picture; its gradient flows (`loss.backward()` works).
- [x] T008 [P] [US2] `tests/unit/test_recall_at_k.py`: `recall_at_k` from `zen_glasses.evaluate.metrics` matches hand-computed Recall@1 and Recall@5 on a small score matrix (for example 4 queries, 6 objects).
- [x] T009 [P] [US2] `tests/unit/test_last_seen.py`: `last_seen` from `zen_glasses.memory.last_seen` returns the latest sighting, the highest score among sightings at that latest time, and `None` for an object never seen.
- [x] T010 [P] [US2] `tests/unit/test_backbone.py`: building the backbone with `pretrained=False` and `vit_tiny_patch16_224` at image size 64 makes no network call (monkeypatch `socket.socket.connect` to raise), gives a model with `blocks` and `norm`, and `EmbeddingModel` returns L2-normalised outputs of `embed_dim`.

### Code (until the tests pass)

- [x] T011 [P] [US2] Move `pk_batches` from the prototype's `src/train.py` to `src/zen_glasses/data/sampler.py`, unchanged.
- [x] T012 [P] [US2] Move `recall_at_k` to `src/zen_glasses/evaluate/metrics.py`, unchanged.
- [x] T013 [P] [US2] Move `last_seen` to `src/zen_glasses/memory/last_seen.py`, unchanged.
- [x] T014 [US2] Move the prototype's `src/model.py`: `batch_hard_triplet_loss` to `src/zen_glasses/models/losses.py`; `load_backbone`, `EmbeddingModel` and `load_trained` (keep `weights_only=True`) to `src/zen_glasses/models/embedding.py`. `load_backbone(name, pretrained, image_size)` takes the backbone from config (research R3); `EmbeddingModel` takes the same arguments. Everything else is unchanged.

**Checkpoint**: `uv run pytest tests/unit` is green.

---

## Phase 4: User Story 1 — the whole pipeline on fake data with one command (Priority: P1)

**Goal**: `make smoke` runs fake data → centre crop → train → evaluate on CPU in under 5 minutes, with no download, locally and in CI (`data-fake-set`).

**Independent test**: on a fresh clone, `make setup && make smoke` succeeds; `git status` stays clean.

### Tests first

- [x] T015 [US1] `tests/pipeline/test_data_fake_set.py::test_data_fake_set`: run `scripts/make_fake_data.py --out <tmp_path>` with a small number of clips (add a `--clips` option, or reuse the script's constant through a parameter) and check the layout `<out>/<session>/<object_id>/clip*.mp4` for sessions s1–s4 and every object in `configs/fake.yaml`, plus the walk-through video. It must not write to `data_fake/` or any config file.
- [x] T016 [US1] Add `weights/yolov8s-worldv2.pt` and `data_fake/walkthrough.mp4` to `MUST_BE_IGNORED` in `tests/test_repo_hygiene.py` (adding cases only; nothing removed or loosened).

### Code

- [x] T017 [US1] Move `scripts/make_fake_data.py`: import from `zen_glasses`, add `--out` (default `data_fake/raw`, walk-through video next to it in `data_fake/`) and the clip-count option from T015, and stop writing a config file (research R5).
- [x] T018 [P] [US1] Move the prototype's `src/detect.py` to `src/zen_glasses/perception/detect.py`. The detector weights path becomes `weights/yolov8s-worldv2.pt` (ignored folder). Keep the lazy `ultralytics` import inside `Detector.__init__`, so centre-crop runs never load it.
- [x] T019 [US1] Move `src/crop.py` to `src/zen_glasses/data/crop.py`, runnable as `python -m zen_glasses.data.crop --config C [--no-detect] [--min-conf F]`. With `--no-detect` it must not import `ultralytics`.
- [x] T020 [US1] Move `src/train.py` to `src/zen_glasses/train/runner.py` with a `train/__main__.py` so `python -m zen_glasses.train --config C` works. Use `zen_glasses.data.sampler.pk_batches` and the config's backbone, for both the trained model and the frozen gallery (baseline A). Add `runs/<run>/metadata.json` (config as loaded, seed, `git rev-parse HEAD` or `"unknown"` if git is unavailable, Python, torch, timm and numpy versions, device, start time). Otherwise keep the logic.
- [x] T021 [US1] Move `src/evaluate.py` to `src/zen_glasses/evaluate/baselines.py` with `evaluate/__main__.py`. Add `--split {val,test}` (default `val`), with the gallery per split from research R4: train sessions only for `val` (baseline B fitted on train only), train plus validation for `test`. Write `summary.csv` and `per_query.csv` into the run folder, not `results/` (research R4). Add a `split` column and a `backbone` column (`pretrained` or `stand-in (random weights)`) to `summary.csv`, and print the table.
- [x] T022 [US1] Add a `smoke` target to the `Makefile`, extending `.PHONY`: `scripts/make_fake_data.py`, then `zen_glasses.data.crop --config configs/fake.yaml --no-detect`, then `zen_glasses.train --config configs/fake.yaml`, then `zen_glasses.evaluate --config configs/fake.yaml`, each through `uv run --locked`, with `ZEN_DEVICE=cpu` (research R10).
- [x] T023 [US1] Add a `smoke` job to `.github/workflows/checks.yml`: same pinned checkout and setup-uv steps and env as the `python` job, `timeout-minutes: 20`, `make setup` then `make smoke` (research R8). Do not change the other jobs, except raising the `python` job's timeout if the torch install needs it.
- [x] T024 [US1] Run `time make smoke` locally. It must be under 5 minutes; if it is not, shrink `configs/fake.yaml` (epochs, batches, image size), not the code. Then run `git status` and confirm no tracked file changed.

**Checkpoint**: `make check` and `make smoke` are green.

---

## Phase 5: User Story 3 — lab app, animation and the real-data path (Priority: P2)

**Goal**: nothing the prototype could do is lost.

**Independent test**: after `make smoke`, the animation command writes its GIF, and the lab app loads on the fake config.

- [x] T025 [P] [US3] Move `src/embed_animation.py` to `src/zen_glasses/train/animation.py`, runnable as `python -m zen_glasses.train.animation --config C`.
- [x] T026 [P] [US3] Move the `Memory` class and the command-line `main` from `src/memory.py` to `src/zen_glasses/perception/video_memory.py`, importing `last_seen` from `zen_glasses.memory.last_seen` (research R2). It takes the backbone from config through `load_trained`.
- [x] T027 [US3] Move `app/app.py`: import from `zen_glasses` (drop the `sys.path` hack), read `summary.csv` from the run folder, build the baseline backbone from config, and label the untrained model "pretrained" or "stand-in (random weights)" from `backbone.pretrained`. Default config `configs/prototype.yaml`, overridable with `?config=configs/fake.yaml`.
- [x] T028 [US3] After `make smoke`, run the animation on the fake config and start the lab app (`uv run streamlit run app/app.py --server.headless true`). Check the page loads with no exception in the server log. The orchestrator also checks it in the browser.

---

## Phase 6: Polish

- [x] T029 [P] In `AGENTS.md`: change the "Package layout" row to "Decided" and add `make smoke` under Commands (remove it from the "Not built yet" line). Change nothing else.
- [x] T030 [P] Add a short "Run the pipeline" section to `docs/README.md` with the commands of `specs/001-move-prototype/contracts/cli.md` (fake data, smoke, animation, lab app, real data). Keep its plain style.
- [x] T031 Run `make format`, then the full local gate: `make check`, `make smoke`, `make security`. Report each result exactly (pass or fail, with output for failures). Do not commit.

---

## Dependencies

- Phase 1 → Phase 2 → Phase 3 (US2) → Phase 4 (US1) → Phase 5 (US3) → Phase 6.
- US1 needs US2's moved modules (sampler, losses, embedding). US3 needs US1's run folder.
- Inside a phase, `[P]` tasks touch different files and can be done in any order. The tests (T006–T010, T015) come before their code.

## Implementation strategy

The MVP is Phases 1–4 (tests plus `make smoke` green). Phase 5 restores the lab app and the animation, and Phase 6 updates the docs. All of it ships in one pull request (one task, one PR).
