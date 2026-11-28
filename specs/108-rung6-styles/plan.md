# Implementation Plan: Rung 6, how much to fine-tune

**Branch**: `task/108-rung6-styles` | **Date**: 2026-11-28 | **Spec**: [spec.md](spec.md)

## In short

Add our own `LoRALinear` wrapper and an `apply_lora` function, an LLRD parameter-group builder, two optional config keys, parameter counts and timing in the run record, and 10 variant configs. No new dependency.

## Technical Context

Python 3.12; torch, timm (present). Tests on CPU with the `stand_in` ViT (12 blocks at `vit_tiny`; `qkv` is `nn.Linear(192, 576)`); no network.

## Constitution Check

I–VI pass. A small own wrapper beats a new dependency for readability (principle VI). Fair comparison is enforced by a config test.

## Privacy and security: rules touched

None (no new dependency, no download).

## Experiment integrity

| Question | Answer |
|---|---|
| Rung | 6: last-2 / full / LoRA r ∈ {4, 8, 16}, each ± LLRD |
| Splits | SOP train/val |
| Leakage | Unchanged; validation only |
| Seeds and config | `configs/rung6/*.yaml`; same budget; the winner gets seeds 0–2 (task 106) |
| Metrics | Validation Recall@1, trainable weights, training seconds |
| Fairness note | The loss is the rung 4 baseline until the rung 5 winner is known (spec gap) |

## Performance: targets touched

`speed-rung-training`: rung 6 records the training seconds per variant, so the report can show the speed–accuracy trade-off.

## Design decisions

1. **`models/lora.py`**: `class LoRALinear(nn.Module)` wraps a frozen `nn.Linear` `base`, adding `A: (rank, in)` (Kaiming-uniform init) and `B: (out, rank)` (zeros). `forward(x) = base(x) + (x @ A.T @ B.T) * (alpha / rank)`. `apply_lora(backbone, rank, alpha)` replaces `block.attn.qkv` in every block, freezes the backbone first, and returns the number of wrapped layers. It raises for backbones without `blocks`.
2. **LLRD** (`train/param_groups.py`): `backbone_param_groups(backbone, base_lr, decay) -> list[dict]`, giving one group per depth level as in spec US2. Parameters are matched by name prefix: `patch_embed.`, `cls_token`, `pos_embed`, `reg_token` → level 0; `blocks.{i}.` → level i + 1; `norm.` and the rest → top (`base_lr`). Groups with no trainable parameters are dropped. With `decay: null`, there is one group at `base_lr`, as today.
3. **Runner**: build the model, apply LoRA if configured (then `set_trainable` is skipped for the backbone, and the LoRA params are trainable), build the head group plus the backbone groups (and the task 107 loss group if present). Log `trainable_params`, `total_params` and `epoch_seconds`, and write `train_seconds` total.
4. **Configs**: `configs/rung6/{last2,full,lora_r4,lora_r8,lora_r16}{,_llrd}.yaml` = `configs/rung4.yaml` with `rung: 6`, own `run_name`, the variant keys (`unfreeze_blocks: 2` / `"all"` / `0` + `lora: {rank, alpha: 2 × rank}`), `llrd: 0.75` for `_llrd` (the middle of 0.65–0.9) with `search.space` gaining `training.llrd` float 0.65–0.9 for `_llrd` variants only. Same `search` budget everywhere. A top comment says the loss block follows the rung 5 winner.

## Test levels used

- Unit: `test_lora.py` (output unchanged at init; only `A`/`B` trainable in the backbone; counts by rank; refusal for ResNet-18); `test_llrd.py` (learning rates per group for a 12-block stand-in with decay 0.8; `null` gives one group); config-check additions; `test_rung6_configs.py` (10 files; same budget; only variant keys differ).
- Pipeline: `test_rung6_fake.py`: a short fake run with `lora: {rank: 4, alpha: 8}` and one with `llrd: 0.8` + `unfreeze_blocks: all`; both write `trainable_params` and `train_seconds`.

## Project Structure

```text
src/zen_glasses/models/lora.py          # LoRALinear, apply_lora
src/zen_glasses/train/param_groups.py   # backbone_param_groups (LLRD)
src/zen_glasses/train/runner.py         # LoRA, groups, counts, timing
src/zen_glasses/models/embedding.py     # EmbeddingModel / load_trained aware of model.lora (checkpoint records rank, alpha)
src/zen_glasses/common.py               # check_config: model.lora, training.llrd
configs/rung6/*.yaml (10)
tests/unit/test_lora.py, test_llrd.py, test_rung6_configs.py; tests/pipeline/test_rung6_fake.py
```
