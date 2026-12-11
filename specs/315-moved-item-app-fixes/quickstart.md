# Quickstart: the moved-item check and the camera cutoff

> **In short.** Record labelled close-ups in three places with the laptop camera, choose the camera cutoff from the first two places, then score the third place before and after. Everything runs on the laptop. The close-ups stay in `datasets/`, which git ignores.

## What you need

- Packages in `artifacts/`: our model (`zen-ft`, trained by us) and `dinov3-frozen` (pretrained). The detector weights in `weights/`.
- Two lookalike items you will teach (for example two similar bottles, `bottle_a` and `bottle_b`), and one or two untaught objects of the same kind.
- Three places: a desk, a second place (for example the kitchen) and another room with different light and clutter.
- **No people in view.** If a person or a face appears in a close-up, delete that file.

## 1. Record (about 15 minutes)

```bash
uv run python scripts/moved_item_record.py --config configs/moved_item_check.yaml --kind bottle
```

The window says what to do. For each place it asks for each item in turn. It cuts close-ups the same way teaching does and saves them under `datasets/moved_item_live/<date>/`:

| Folder | Place | What is shown | Close-ups |
|---|---|---|---|
| `teach/<item>/` | Desk | Each taught item, turned slowly | 10 each |
| `teach_again/<item>/` | Second place | Each taught item, turned slowly | 10 each |
| `calibrate/<item>/`, `calibrate/untaught/` | Second place | Each item, then the untaught objects, held and moved | 30 each |
| `find/<item>/`, `find/untaught/` | Other room | The same | 30 each |

Record `find` last and do not look at its scores before step 3.

## 2. Choose the camera cutoff

```bash
uv run python -m zen_glasses.evaluate.camera_cutoff --config configs/moved_item_check.yaml \
    --package artifacts/zen-ft --pictures datasets/moved_item_live/<date>
```

It prints the cutoff, the share of names right and the share of taught pictures named, and saves `results/camera_cutoff_<package>_<date>.json` and its table. It changes nothing until you add `--write`, which sets the package's `threshold` and keeps `package_threshold`. `--reset` puts the package's own number back. Do the same for `artifacts/dinov3-frozen`.

## 3. Score before and after

```bash
uv run python -m zen_glasses.evaluate.moved_item_live --config configs/moved_item_check.yaml \
    --package artifacts/zen-ft --package artifacts/dinov3-frozen --pictures datasets/moved_item_live/<date>
```

It prints four rows for each model (before, views only, cutoff only, after) and saves `results/moved_item_live_<date>.csv`. Running it again gives the same numbers.

## 4. CORe50, once it is downloaded and approved

```bash
uv run python -m zen_glasses.evaluate.moved_item_live --config configs/moved_item_check.yaml \
    --package artifacts/zen-ft --core50 datasets/core50/core50_128x128 \
    --teach s1 --teach-again s2 --calibrate s4 --find s5 --untaught o5,o10,o15,o20,o25,o30,o35,o40,o45,o50
```

Sessions 3, 7 and 10 are refused. The sessions above are an example; use the check session the ladder's split file names.

## Expected results of the automatic checks

`make check` passes, including the new tests listed in [tasks.md](tasks.md).
