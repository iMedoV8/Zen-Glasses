# Feature Specification: DINOv3-small as the main backbone

**Feature Branch**: `task/113-dinov3-backbone` · **Feature folder**: `specs/113-dinov3-backbone` · **Created**: 2026-11-28 · **Status**: Draft

**Input**: The team lead's decision on 2026-11-28: "use DINOv3". This changes [Decision 2](../../docs/design.md#decisions) from "DINOv2-small unless quick test 'Backbone' shows DINOv3-small clearly better" to "DINOv3-small", after reading its licence.

## In short

The training ladder's pretrained rungs (1 to 8) start from DINOv3-small instead of DINOv2-small. The code learns one new backbone name, `dinov3_small`, the ladder configs use it, and the untrained model package is called `dinov3-frozen`. DINOv2-small stays available, because quick test "Backbone" still compares the two on SOP validation pictures and both rows go in the report. Done means every pretrained rung config names `dinov3_small`, the tests prove the new backbone works with every training style (last blocks, full, LoRA, layer-wise rate decay) without a network, and the documents say DINOv3-small.

**Words used here**:
- **Backbone**: the pretrained network that turns a picture into numbers; our head sits on top of it.
- **CLS token**: the one summary vector a vision transformer keeps for the whole picture. We use it as the picture's fingerprint for both DINOv2 and DINOv3.
- **Patch size**: DINOv3 cuts a picture into 16 × 16 pixel squares, DINOv2 into 14 × 14. The picture size must be a multiple of it.

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Train the ladder on DINOv3-small (Priority: P1)

**Acceptance Scenarios**:

1. **Given** `backbone: {name: dinov3_small, pretrained: true}`, **When** a config is loaded, **Then** it passes the config check, and the model is timm's `vit_small_patch16_dinov3.lvd1689m` with a 384-number CLS-token output.
2. **Given** `dinov3_small` with `unfreeze_blocks: 2`, `"all"`, LoRA, or layer-wise rate decay, **When** the model is built (without weights, in tests), **Then** each style trains exactly the parts it trains for DINOv2 today.
3. **Given** `image_size` that is not a multiple of 16, **When** a `dinov3_small` config is loaded, **Then** it stops at once and says the size must be a multiple of 16.
4. **Given** the rung 1 to 8 configs, **When** read, **Then** every one names `dinov3_small` (rung 0 keeps ResNet-18 from scratch; the fake configs keep `stand_in`).

### User Story 2 - The untrained package is named after its backbone (Priority: P2)

**Acceptance Scenarios**:

1. **Given** a rung 1 run on `dinov3_small`, **When** it is exported, **Then** the package is named `dinov3-frozen` and goes to `artifacts/dinov3-frozen/` by default. A `dinov2_small` run still gives `dinov2-frozen`.

### Edge Cases

- Tests never download weights: they build `dinov3_small` with `pretrained: false` and the network blocked.
- The licence (DINOv3 License, Meta, 19 August 2025) is recorded in [research.md](research.md). Weights never go in git; anyone we give a model built on DINOv3 to also gets the licence; the report acknowledges DINOv3.

## Requirements *(mandatory)*

| Requirement | Defined in | Shown to be met by |
|---|---|---|
| `train-ladder` | [docs/requirements.md §13](../../docs/requirements.md#13-training-and-evaluation) | User Story 1 (rung 1 becomes frozen DINOv3-small) |
| `privacy-nothing-in-git` | [docs/requirements.md](../../docs/requirements.md) | Edge cases; the hygiene test also covers `artifacts/dinov3-frozen/` |

**Build-order step**: training ladder groundwork, before the first real rung runs.

- **FR-001**: `BACKBONES["dinov3_small"] = "vit_small_patch16_dinov3.lvd1689m"`, built with the CLS token as output (`global_pool="token"`).
- **FR-002**: The config check refuses an `image_size` that is not a multiple of the backbone's patch size (16 for `dinov3_small` and `stand_in`, 14 for `dinov2_small`).
- **FR-003**: Rung 1 to 8 configs use `dinov3_small`.
- **FR-004**: `export_frozen` names the package `dinov3-frozen` / `dinov2-frozen` / `<name>-frozen`, and writes to `artifacts/<package name>/` by default.
- **FR-005**: Decision 2, the tech stack row, the word lists and the requirement `train-ladder` say DINOv3-small; quick test "Backbone" becomes a reported comparison, not a gate.

### Gaps found

- Quick test "Backbone" needs SOP validation pictures (task 201). It runs when they exist; the comparison is rung 1 run twice (once per backbone) plus a paired bootstrap of Recall@1, and is not built here.

## Success Criteria *(mandatory)*

- **SC-001**: New tests pass with no network; all existing tests pass unchanged.
- **SC-002**: `make smoke` still passes (it uses `stand_in`).
