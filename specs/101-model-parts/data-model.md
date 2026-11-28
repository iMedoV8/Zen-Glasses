# Data model: Shared model parts and the training runner

> **In short.** The config shape, the run record and the checkpoint after this task.

## Config (`configs/*.yaml`)

Data keys from task 001 stay as they are: `data_dir`, `run_name`, `splits`, `frames_per_second`, `image_size`, `objects`. The model and training blocks become:

```yaml
rung: null                 # optional: an integer 0-8 when the config is a ladder rung; recorded only
backbone:
  name: stand_in           # resnet18 | dinov2_small | stand_in (or their timm names)
  pretrained: false        # stand_in must be false
model:
  unfreeze_blocks: 2       # integer >= 0 (ViT backbones) or "all"; resnet18: 0 or "all"
  embed_dim: 128           # integer > 0
training:
  loss: triplet            # only "triplet" today
  margin: 0.2              # number > 0
  miner: batch_hard        # only "batch_hard" today
  batch: {p: 4, k: 2}      # integers >= 2 and >= 1
  batches_per_epoch: 2     # integer > 0
  epochs: 2                # integer > 0
  lr: {head: 3.0e-4, backbone: 1.0e-5}   # numbers > 0
  weight_decay: 1.0e-4     # number >= 0
  seed: 42                 # integer
```

Mapping from task 001's keys: `training.objects_per_batch` → `training.batch.p`; `images_per_object` → `batch.k`; `learning_rate` → `lr.head`; `backbone_learning_rate` → `lr.backbone`; `unfreeze_blocks` and `embed_dim` → `model:`; the hard-coded weight decay 1e-4 → `training.weight_decay: 1.0e-4`. `fake.yaml` and `prototype.yaml` keep their current values.

## Run record (`runs/<run>/metadata.json`)

```json
{
  "config": {"...": "the config as read and checked"},
  "seed": 42,
  "git_commit": "abc123… or unknown",
  "versions": {"python": "3.12.x", "torch": "…", "torchvision": "…", "timm": "…", "numpy": "…"},
  "device": "cpu",
  "started_at": "2026-11-28T…Z",
  "splits": {"train": {"crops": 1234, "sha256": "…"}, "val": {"…": "…"}, "test": {"…": "…"}}
}
```

## Checkpoint (`runs/<run>/best.pt`, loaded with `weights_only=True`)

`state_dict`, `backbone_name`, `pretrained`, `unfreeze_blocks`, `embed_dim`, `image_size`, `object_ids`, `epoch`, `threshold`. `load_trained(run_dir, device)` rebuilds the model from these alone (no config needed).
