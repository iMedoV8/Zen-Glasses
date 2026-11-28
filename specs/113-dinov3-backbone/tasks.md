# Tasks: DINOv3-small as the main backbone

Tests come before the code they check. Every test runs with the network blocked and `pretrained: false`.

## Phase 1: Tests (write, run, see them fail)

- [ ] T001 [P] [US1] In `tests/unit/test_backbones.py`, add `("dinov3_small", 384)` as a new case of the build test, and a new test `test_dinov3_uses_cls_token`: `build_backbone("dinov3_small", False, 64)` has `global_pool == "token"` and returns shape (2, 384) for a (2, 3, 64, 64) input.
- [ ] T002 [P] [US1] In `tests/unit/test_backbones.py`, new test `test_dinov3_training_styles`: on `dinov3_small` (64 px, no weights), `set_trainable(..., 2)` trains only the last two blocks and the final norm; `apply_lora` wraps all 12 `attn.qkv` layers; `backbone_param_groups(..., decay=0.9)` puts `cls_token`, `reg_token` and `patch_embed` in the lowest-rate group.
- [ ] T003 [P] [US1] In `tests/unit/test_config_check.py`, new test: `image_size: 230` with `dinov3_small` stops with a message naming 16; `224` passes; `224` with `dinov2_small` passes and `230` names 14.
- [ ] T004 [P] [US1] New test (in `tests/unit/test_config_check.py` or a new `tests/unit/test_ladder_configs.py`): every `configs/rung[1-8].yaml`, `configs/rung5/*.yaml` and `configs/rung6/*.yaml` loads with the raw-YAML check and names `dinov3_small`; `configs/rung0.yaml` names `resnet18`.
- [ ] T005 [P] [US2] In `tests/pipeline/test_zen_ft_export.py` or `tests/unit/`, new test for the package-name rule: a helper `frozen_package_name(kind)` gives `dinov3-frozen` for `dinov3_small` and its timm name, `dinov2-frozen` for `dinov2_small`, `stand_in-frozen` for `stand_in`.
- [ ] T006 [P] Add `"artifacts/dinov3-frozen/manifest.json"` to the list in `tests/test_repo_hygiene.py` (add only).

## Phase 2: Code

- [ ] T007 [US1] `src/zen_glasses/models/backbones.py`: add `"dinov3_small": "vit_small_patch16_dinov3.lvd1689m"`; build it with `global_pool="token"`; add `PATCH_SIZES = {"dinov2_small": 14, "dinov3_small": 16, "stand_in": 16}` (keyed by short name; look up timm names too).
- [ ] T008 [US1] `src/zen_glasses/common.py` `check_config`: refuse `image_size` not a multiple of the backbone's patch size, message `image_size: must be a multiple of <n> for <backbone>`.
- [ ] T009 [US2] `src/zen_glasses/export/package.py`: add `frozen_package_name(kind)`; `export_frozen` uses it for the name and for the default folder `artifacts/<name>`. Update the docstring in `src/zen_glasses/models/package.py`.
- [ ] T010 [US1] Change `backbone.name` from `dinov2_small` to `dinov3_small` in `configs/rung1.yaml` … `configs/rung8.yaml`, `configs/rung5/*.yaml`, `configs/rung6/*.yaml`. Leave `configs/prototype.yaml`, `configs/rung0.yaml` and every `fake*.yaml` as they are.

## Phase 3: Documents (orchestrator)

- [ ] T011 Decision 2 in `docs/design.md`; the tech row in `AGENTS.md`; `docs/README.md`, `docs/training-and-data.md` (§2 table, §2.5 quick test "Backbone" becomes a comparison, licence table), `docs/system.md` (package name), `docs/requirements.md` (`train-ladder` rung 1), `docs/implementation-plan.md` (Phase 1.3 quick test and the hand-over table).

## Phase 4: Gate

- [ ] T012 `make check`, `make smoke`, `make security`.

## Dependencies

T001–T006 before T007–T010. T011 is independent of the code.
