# Data model: Move the prototype in

> **In short.** The files the moved pipeline reads and writes. These are the prototype's own shapes, kept as they are, plus `metadata.json`.

## Recordings and crops (input, git-ignored)

```text
<data_dir>/raw/<session>/<object_id>/<clip>.mp4      # one item per clip; the folder name is the label
<data_dir>/crops/<session>/<object_id>/<clip>_NNNN.jpg
```

- **Crop**: `path`, `session`, `object_id`. Listed by `common.list_crops(cfg, sessions)`.
- Sessions are mapped to `train`, `val` and `test` in the config's `splits`. Fake data: s1, s2 → train; s3 → val; s4 → test.

## Config (`configs/*.yaml`, tracked)

The prototype's keys (`data_dir`, `run_name`, `splits`, `frames_per_second`, `image_size`, `objects[]`, `training{}`) plus:

```yaml
backbone:
  name: vit_small_patch14_dinov2.lvd142m   # fake.yaml: vit_tiny_patch16_224
  pretrained: true                         # fake.yaml: false (stand-in, random weights)
```

## Run folder (`runs/<run_name>/`, git-ignored)

| File | Written by | Holds |
|---|---|---|
| `metadata.json` | training (new) | config as loaded, seed, git commit, Python and library versions, device, start time |
| `best.pt` | training | state dict, embed_dim, object_ids, epoch, threshold (loaded with `weights_only=True`) |
| `log.csv` | training | loss and validation Recall@1 per epoch |
| `snapshots.npz` | training | fingerprints per epoch, for the animation |
| `gallery_ours.npz`, `gallery_frozen.npz` | training | gallery fingerprints for the trained model and baseline A |
| `summary.csv`, `per_query.csv` | evaluation (moved here from `results/`) | scores per method; one row per query picture; includes the split scored and a `backbone` column (pretrained or stand-in) |
| `watch_it_learn.gif`, `watch_it_learn_*.png` | animation | the "watch it learn" picture and still frames |

## Sighting (in memory, not stored)

`{time, object_id, score, runner_up, confident, all_scores, box, crop, frame}`. Only sightings with `confident = true` are kept. `memory.last_seen(sightings, object_id)` returns the latest one (the highest score among ties), or `None`.
