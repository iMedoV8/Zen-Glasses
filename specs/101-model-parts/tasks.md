---

description: "Task list for task 101: shared model parts and the training runner"
---

# Tasks: Shared model parts and the training runner

**Input**: [plan.md](plan.md), [spec.md](spec.md), [research.md](research.md), [data-model.md](data-model.md), [contracts/python-api.md](contracts/python-api.md), [quickstart.md](quickstart.md)

**Tests**: MANDATORY and first (constitution, principle II). Each new test is seen to FAIL before its code. Existing tests (`tests/unit/test_backbone.py`, `test_sampler.py`, `test_triplet_loss.py`, `test_recall_at_k.py`, `test_last_seen.py`, `tests/pipeline/test_data_fake_set.py`, `tests/test_repo_hygiene.py`) are **not edited**, and must still pass. The repeatability test is named after `repeat-run-records`.

## Format: `[ID] [P?] [Story] Description`

`T001` is the task's number; `[P]` can run alongside other `[P]` tasks (different files); `[US1]` is user story 1 of the spec.

---

## Phase 1: Setup

- [ ] T001 Read `src/zen_glasses/models/embedding.py`, `train/runner.py`, `common.py`, `evaluate/baselines.py`, `perception/video_memory.py`, `app/app.py` and both configs, and list every place that reads `cfg["training"]`, `cfg["backbone"]`, `load_backbone` or `load_trained`. (No code change.)

---

## Phase 2: User Story 2 — a wrong config fails at once (Priority: P1)

**Goal**: `load_config` refuses bad configs with a plain message (research R2, R7; data-model.md).

**Independent test**: `uv run pytest tests/unit/test_config_check.py`.

- [ ] T002 [US2] Write `tests/unit/test_config_check.py`. Start from a valid config dict (the new `configs/fake.yaml` shape from data-model.md) and check that `check_config` from `zen_glasses.common`: accepts it; raises `ConfigError` naming the key for an unknown key (top level, in `model:` and in `training:`); names the setting for a wrong type (`epochs: "2"`, `batch: {p: 1, k: 2}`, `lr.head: 0`); refuses an unknown backbone; refuses `stand_in` with `pretrained: true`; refuses `unfreeze_blocks: 2` for `resnet18`; refuses `miner: random` with a message containing "not built yet" and "103", and `loss: arcface` with "not built yet" and "107". Also check that `load_config("configs/fake.yaml")` succeeds. Run it and see it FAIL.
- [ ] T003 [US2] Add `ConfigError` and `check_config(cfg)` to `src/zen_glasses/common.py`. `load_config` reads the YAML, calls `check_config` on the **raw** dict first (so a missing key gives a `ConfigError`, not a `KeyError`), and only then adds the derived fields (`data_dir` resolved, `run_dir`, `objects_by_id`); `check_config` never sees or requires those derived fields. Use plain checks (no new dependency). Messages say the setting's dotted name and the allowed values. Data keys from task 001 are checked only for presence (`data_dir`, `run_name`, `splits` with train/val/test, `image_size`, `objects`); `frames_per_second` and `rung` are optional.
- [ ] T004 [US2] Rewrite `configs/fake.yaml` and `configs/prototype.yaml` into the new shape with the **same values** (mapping in data-model.md; weight decay 1.0e-4; `rung: null`).

**Checkpoint**: `test_config_check.py` passes.

---

## Phase 3: User Story 3 — the model from named parts, behind the Embedder (Priority: P1)

**Goal**: backbones, trainable parts, head and `Embedder` (research R1, R3, R4; contracts/python-api.md).

**Independent test**: `uv run pytest tests/unit/test_backbones.py tests/unit/test_embedder.py tests/unit/test_backbone.py`.

- [ ] T005 [P] [US3] Write `tests/unit/test_backbones.py` (block network access with a monkeypatched `socket.socket.connect`, like `test_backbone.py`): `build_backbone("resnet18", False, 64)` and `build_backbone("stand_in", False, 64)` build with `num_features` 512 and 192; an unknown name raises `ValueError` listing the three names; `set_trainable(vit, 2)` leaves exactly the last 2 blocks and the final norm trainable and everything else frozen; `set_trainable(vit, 0)` freezes all; `set_trainable(resnet, "all")` makes all trainable; `set_trainable(resnet, 2)` raises `ValueError`; `ProjectionHead(192, 128)` has layer types Linear, BatchNorm1d, ReLU, Linear and outputs 128 numbers; `EmbeddingModel(name="resnet18", pretrained=False, image_size=64, unfreeze_blocks="all")` returns rows of length 1. Run it and see it FAIL.
- [ ] T006 [P] [US3] Write `tests/unit/test_embedder.py`: wrap a stand-in `EmbeddingModel` in `TorchEmbedder(model, name="stand_in", dim=16, image_size=64, device="cpu")`; it satisfies the `Embedder` protocol (`isinstance` with a `runtime_checkable` protocol, or attribute checks); `embed` of three random `uint8` arrays of different sizes, shape (H, W, 3), returns shape (3, 16), `float32`, rows of length 1; `embed([])` returns shape (0, 16). Run it and see it FAIL.
- [ ] T007 [US3] Create `src/zen_glasses/models/backbones.py` with `BACKBONES`, `build_backbone` and `set_trainable` (research R1, R4). `stand_in` with `pretrained=True` raises `ValueError`.
- [ ] T008 [US3] In `src/zen_glasses/models/embedding.py`: add `ProjectionHead` (research R3); make `EmbeddingModel` use `build_backbone`, `set_trainable` and `ProjectionHead`, keeping its keyword signature (`name`, `pretrained`, `image_size`, `embed_dim=128`, `unfreeze_blocks=2`, now also accepting `"all"`); keep `load_backbone(name, pretrained, image_size)` as a thin alias of `build_backbone`; make `load_trained(run_dir, device)` rebuild the model from the checkpoint alone (data-model.md keys), keep `weights_only=True`, and raise a plain error for a task-001-format checkpoint (no `backbone_name` key).
- [ ] T009 [US3] Create `src/zen_glasses/models/embedder.py` with the `Embedder` protocol (`runtime_checkable`) and `TorchEmbedder`. It uses the existing eval transform from `common.py` on RGB arrays (via PIL), runs under `torch.inference_mode()`, and L2-normalises the output.

**Checkpoint**: the three test files pass; `test_backbone.py` is unchanged and green.

---

## Phase 4: User Story 1 — train from a config, with a full run record (Priority: P1)

**Goal**: `train(cfg, run_dir=None)` plus `metadata.json` with split fingerprints (research R5, R6; spec FR-006, FR-007).

**Independent test**: `uv run pytest tests/pipeline/test_repeat_run_records.py`.

- [ ] T010 [US1] Write `tests/pipeline/test_repeat_run_records.py::test_repeat_run_records`. In `tmp_path`, make a tiny crop set in the session layout (`<tmp>/crops/<session>/<object>/<n>.jpg`, 3 objects, sessions s1 and s2 train, s3 val, s4 test, 4 small random-noise JPEGs each, made with numpy and PIL with a fixed seed), and a config in the new shape with `data_dir` = that folder (absolute), `backbone: stand_in`, `image_size: 32`, `epochs: 2`, `batches_per_epoch: 2`, `batch: {p: 3, k: 2}`. Set `ZEN_DEVICE=cpu` with monkeypatch. Call `train(load_config(path), run_dir=tmp_path / "run_a")` and again with `run_b`. Check that the `val_recall_at_1` columns of both `log.csv` files differ by at most 0.005 per epoch; that `metadata.json` has `config`, `seed`, `git_commit`, `versions` (python, torch, torchvision, timm, numpy), `device` == "cpu", `started_at`, and `splits` with train/val/test, each with `crops` and a 64-hex `sha256`; that both runs have equal split fingerprints; and that adding one JPEG to s1 changes only the train fingerprint (check with `split_fingerprint` directly). It must finish in under 30 seconds. Run it and see it FAIL.
- [ ] T011 [US1] Create `src/zen_glasses/train/records.py` with `split_fingerprint(paths, root)` and `write_run_metadata(run_dir, cfg, device, splits)` (research R5; data-model.md). Git missing or failing gives `"unknown"`, as in task 001's runner.
- [ ] T012 [US1] Refactor `src/zen_glasses/train/runner.py`: `train(cfg, run_dir=None) -> Path` holds the training run (`run_dir` defaults to `cfg["run_dir"]`), and `main()` parses `--config` and calls it. Read the new config keys; use `EmbeddingModel`, `pk_batches` (unchanged), `training.weight_decay`, and `write_run_metadata` with the train, val and test crop paths. Train and val must have crops (task 001's message); the test split may be empty and is recorded with 0 crops. Save the checkpoint with the data-model.md keys. Keep everything else as it is: the per-epoch log, snapshots, threshold, galleries and printed lines.
- [ ] T013 [US1] Update `src/zen_glasses/evaluate/baselines.py`, `src/zen_glasses/perception/video_memory.py` and `app/app.py` to the new `load_trained(run_dir, device)` and `build_backbone`. `perception/video_memory.py` must not import from `train/`, `data/` or `evaluate/` (system.md §2; check with grep).

**Checkpoint**: `make check` and `make smoke` are green.

---

## Phase 5: Polish

- [ ] T014 [P] Add one short paragraph to `docs/README.md`'s "Run the pipeline" section: the config shape lives in `specs/101-model-parts/data-model.md`, and a wrong config stops at once.
- [ ] T015 Run `make format`, then `make check`, `make smoke` (report the wall time) and `make security`. Run quickstart steps 3–5. Report each result exactly. Do not commit.

---

## Dependencies

Phase 1 → Phase 2 (configs in the new shape are needed by everything) → Phase 3 → Phase 4 → Phase 5. T005 and T006 can be written together. T013 needs T008 and T012.

## Implementation strategy

One pull request. Phases 2–4 are the substance; each ends with its tests green.
