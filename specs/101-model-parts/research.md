# Research: Shared model parts and the training runner

> **In short.** The choices this task makes, each with its reason.

## R1. Three backbone names

- **Decision**: `BACKBONES = {"resnet18": "resnet18", "dinov2_small": "vit_small_patch14_dinov2.lvd142m", "stand_in": "vit_tiny_patch16_224"}`. The builder accepts a short name or its timm name (so task 001's configs and `tests/unit/test_backbone.py` keep working), and refuses anything else. `stand_in` must have `pretrained: false`. ResNet-18 is called with `pretrained` from the config; rung 0 sets it to false.
- **Rationale**: the ladder needs exactly these (training-and-data.md §2.1–2.2). A closed list makes a typo fail instead of downloading an unexpected model. DINOv3, if quick test "Backbone" picks it, is one more entry later.

## R2. Where the config check lives

- **Decision**: `check_config(cfg)` in `common.py`, called at the end of `load_config`. It raises `ConfigError` (a `ValueError`) with the setting's name and the allowed values.
- **Rationale**: every command loads configs through `load_config`, including the video indexer in `perception/`, which may not import `train/` (system.md §2). One function on a dict is simpler for students than a class tree, and there is no new dependency.

## R3. The head follows the docs

- **Decision**: `ProjectionHead(in_dim, embed_dim)` = `Linear(in_dim, in_dim) → BatchNorm1d(in_dim) → ReLU → Linear(in_dim, embed_dim)`, then L2 normalisation in `EmbeddingModel.forward`.
- **Rationale**: training-and-data.md §2.1 and the Phase 1.3 sketch both say so. It replaces the prototype's Linear(256) → GELU → Linear. Old `best.pt` files from task 001 no longer load; they live only in ignored `runs/` folders. `load_trained` checks for the new checkpoint keys and says plainly when a checkpoint is from the old format.

## R4. Trainable parts

- **Decision**: one setting `model.unfreeze_blocks`: an integer (the last N transformer blocks plus the final norm become trainable; 0 = fully frozen) or `"all"`. ResNet-18 accepts only `0` or `"all"`.
- **Rationale**: rung 0 trains all of ResNet-18, rungs 3–5 the last 2 ViT blocks, and rung 6 compares last-2 with full. LoRA (rung 6) is added by its own task.

## R5. Run records and split fingerprints

- **Decision**: `train/records.py`. `split_fingerprint(paths, root)` = sha256 over the sorted paths relative to `root` (the config's `data_dir`) and the byte size of each file, one line each. `write_run_metadata(run_dir, cfg, device, splits)` writes the spec's FR-007 fields; `splits` maps train/val/test to their crop paths. These signatures are the ones in contracts/python-api.md. **Known limit**: a file replaced by one of exactly the same size and name is not caught; that is accepted to keep fingerprinting fast on SOP. When split files arrive (task 201), their fingerprint is the sha256 of the file itself; that is added there.
- **Rationale**: `repeat-run-records` asks for splits in the record. Hashing every image's bytes would be slow on SOP's 120,000 pictures; paths plus sizes catch added, removed or replaced files, which is what matters.

## R6. Repeatable on the same machine

- **Decision**: `set_seed(seed)` (Python, numpy, torch) before building the model, and a `random.Random(seed)` for the sampler, as today. No `torch.use_deterministic_algorithms` (it breaks some MPS operations); the requirement only asks for ±0.5 points.
- **Test**: `test_repeat_run_records` trains the stand-in twice on CPU on the same tiny fake crops, and checks that the validation Recall@1 per epoch differs by at most 0.005.

## R7. Allowed options today

| Setting | Allowed now | Refused as "not built yet" | Built by |
|---|---|---|---|
| `training.loss` | `triplet` | `contrastive`, `multi_similarity`, `arcface`, `supcon` | task 107 (rung 5) |
| `training.miner` | `batch_hard` | `random` | task 103 (rung 0) |
| `backbone.name` | `resnet18`, `dinov2_small`, `stand_in` (or their timm names) | — | — |

Anything else is refused as unknown.
