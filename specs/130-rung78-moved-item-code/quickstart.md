# Quickstart for task 130: getting rungs 7 and 8 running

> **In short.** The order of steps from "no data" to "rung 8 running". Every download, upload and paid job needs the team lead's own yes; this file does not give it. Commands are run from the repository folder.

## 1. Downloads (each needs the team lead's yes first)

| Data | Official source | Licence | Where it goes |
|---|---|---|---|
| CORe50 128 px crops | `http://bias.csr.unibo.it/maltoni/download/core50/core50_128x128.zip` (linked from the [official page](https://vlomonaco.github.io/core50/index.html)) | CC BY 4.0 | `datasets/core50/core50_128x128/` |
| PODS | [Hugging Face `chaenayo/PODS`](https://huggingface.co/datasets/chaenayo/PODS) | MIT | `datasets/pods/hf/` |
| ARKitScenes sample, Hypersim subset (about 2,000 photos in total) | Apple's ARKitScenes repository; Apple's Hypersim repository | Apple non-commercial; CC BY-SA 3.0 | `datasets/backgrounds/` |

Write down the SHA-256 of each archive when it arrives (CORe50 publishes none).

## 2. Lists (once, then commit them)

```bash
uv run python -m zen_glasses.data.core50 --write-lists
```

```bash
uv run python -m zen_glasses.data.pods --extract
```

`splits/core50_v1/sessions.json` (the session draw) is already committed. The lists are never edited afterwards; a change makes `v2`.

## 3. Backgrounds: filter, then look

```bash
uv run python -m zen_glasses.data.backgrounds --source datasets/backgrounds
```

Look through every contact sheet in `datasets/backgrounds/contact_sheets/`. Delete from `splits/backgrounds_v1/kept.txt` any photo with a person, a face, a reflection of a person or a personal screen. Then:

```bash
uv run python -m zen_glasses.data.backgrounds --source datasets/backgrounds --recount
```

## 4. Augmentation grid (the one-time look)

```bash
uv run python -m zen_glasses.train.augment_grid --config configs/rung7.yaml --image <an SOP picture> --out results/augmentation_grid.png
```

If a value in `augment_params` should change, change it once now, before any rung 7 job.

## 5. Rung 6: winner and blend (on the laptop, after its runs are downloaded)

```bash
uv run python -m zen_glasses.evaluate.moved_item --run runs/<rung6 run 1> --run runs/<rung6 run 2>
```

The highest `mean` wins. Then blend its seed-0 model and score the blends next to it (a = 1):

```bash
uv run python -m zen_glasses.export.blend --run runs/<winner> --alphas 0.25 0.5 0.75
```

```bash
uv run python -m zen_glasses.evaluate.moved_item --run runs/<winner> --run runs/<winner>_wise025 --run runs/<winner>_wise050 --run runs/<winner>_wise075
```

## 6. Rung 7

Copy rung 6's winning model block into `configs/rung7.yaml` (a config-only commit). Build the code package as for rung 6, then the extra package (CORe50 lists and kept backgrounds), and upload both only after the team lead's yes:

```bash
uv run python -m zen_glasses.sagemaker.launch build-extra --out <new folder outside git>
```

## 7. Rung 8

Put rung 7's winning `best.pt` in `runs/rung7/`, build a new extra package with `--init-checkpoint runs/rung7/best.pt`, and start rung 8 after the team lead's yes.

## Not here

Scoring the final models on CORe50's test sessions and PODS is a later task.
