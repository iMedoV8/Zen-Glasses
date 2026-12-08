# Plan for task 130: code for rungs 7 and 8

> **In short.** Most of what rungs 7 and 8 need already exists: a second validation set (`extra_val`), choosing by the average (`selection: mean`), starting from another run (`init_from`), gallery scoring and the head-camera augment. This task adds CORe50 and PODS lists, one new split key (`gallery`), two augment steps, a blend tool, a scoring command, a background filter, two configs, and a second SageMaker picture package. It assumes the recommended answers to the spec's three questions; a different answer changes only the numbers in A and the package in H.

Spec: [spec.md](spec.md). Research, data model and command shapes are folded into this file to keep it short.

## Technical context

Python 3.12, `uv`, PyTorch + timm (DINOv3-small), OpenCV, pandas/pyarrow (already installed), ultralytics (YOLO-World, already on disk), OpenCV YuNet (on disk at `~/.zen-glasses/face-models/yunet/`, checked by size and SHA-256 as task 307 does). No new dependency. Tests: pytest with tiny generated folders and the stand-in backbone; no downloads.

## Design

### A. CORe50 lists: `src/zen_glasses/data/core50.py`
- **Layout read:** `datasets/core50/core50_128x128/s<N>/o<M>/C_<NN>_<MM>_<FFF>.png` (official page). Label = object folder (`o1`…`o50`); session = session folder.
- **Session draw** (`draw_sessions()`): test = s3, s7, s10; `random.Random(0)` picks the check session from the other 8 (sorted), then the teaching session from the remaining 7. Written now to `splits/core50_v1/sessions.json`; a test checks the file equals the draw.
- **Lists** (`python -m zen_glasses.data.core50 --write-lists`, after the download): `train.txt` (every 5th frame of the 7 training sessions), `teach.txt` (10 evenly spaced frames per object of the teaching session), `check.txt` (every 5th frame of the check session), `test.txt` (every 5th frame of s3, s7, s10). Paths relative to `datasets/core50/core50_128x128`. Refuses to overwrite existing lists (`v1` is never edited).
- `teach.txt` pictures may also be in `train.txt` on purpose: rung 8 learns the taught objects, as the wearer would. The overlap test covers `train`/`teach` vs `check` vs `test`.
- **Reading:** `read_split_file` gets a second label rule, `core50_object` (label = parent folder, session = grandparent folder). `check_config` and `extra_val` accept it.

### B. PODS lists: `src/zen_glasses/data/pods.py`
- Reads the Hugging Face copy as its card describes it: `data/train-*.parquet` (3 teaching pictures per object), `data/test-*.parquet`, `pods_info.json` (`class_to_split`), `pods_image_annos.json` (`test_split` per picture). Test objects = the 70 classes not marked `val`.
- `python -m zen_glasses.data.pods --extract` writes the pictures of the 70 test objects to `datasets/pods/pictures/` and the lists `splits/pods_v1/{teach,in_distribution,pose,distractors,pose_and_distractors}.txt` plus `objects.txt`. If the columns differ from the card, it stops with a clear message (the layout is checked when the data arrives).
- PODS lists are named so no config check accepts them for training, search or `extra_val`; a test proves that.

### C. Moved-item check
- **New optional split key `splits.gallery`**: in gallery scoring, the gallery comes from it when present, else from `train` (today's behaviour). Used in `train/frozen.py` (`score_validation`, `validation_guesses`) and `evaluate/runs.py`.
- **Rung 7:** `extra_val: {name: core50_moved, data_dir: datasets/core50/core50_128x128, splits: {train: splits/core50_v1/teach.txt, val: splits/core50_v1/check.txt}, eval_protocol: gallery, label_rule: core50_object}` (in `extra_val`, `train` is the gallery, as today).
- **Scoring command** `python -m zen_glasses.evaluate.moved_item --run runs/<name> [--run …]`: loads the run's model, scores `check.txt` against `teach.txt`, writes `runs/<name>/moved_item.json` with Recall@1, Recall@5, MAP@R, the object interval (existing `evaluate/intervals.py`, 1,000 draws, seed 0), the run's SOP validation Recall@1 (from its `scores.json`; recomputed when the run is a blend) and the average. Prints one table across runs. Refuses any list named `test.txt`.

### D. Blend: `src/zen_glasses/export/blend.py`
- `python -m zen_glasses.export.blend --run runs/<winner> --alphas 0.25 0.5 0.75` → `runs/<winner>_wise<025|050|075>/` with `best.pt`, the run's config, and `blend.json` (source run and its SHA-256, alpha, original weights SHA-256, `trained_by: us (blended with pretrained DINOv3)`).
- Original weights come from the local Hub cache, offline, checked by SHA-256 (as `sagemaker/job.py` does). Only backbone tensors are mixed; head tensors are copied. LoRA: each `qkv` becomes `base + scale × B·A` first, so the blended model has plain layers.

### E. Augment: `src/zen_glasses/train/augment.py`
- New `augment_params` (checked in `common._AUGMENT_PARAMS`): `background_p` 0.5, `background_border` 0.9, `background_white` 240, `backgrounds: {data_dir: datasets/backgrounds, list: splits/backgrounds_v1/kept.txt}`, `lamp_p` 0.5, `lamp_kelvin` [2700, 6500].
- **BackgroundSwap** (first step, on the full picture): border pixels with all channels ≥ `background_white`; if their share ≥ `background_border`, the mask is the near-white area connected to the border (OpenCV connected components); a random kept photo, random-cropped and resized to the picture, fills it. Kept photos are loaded once at a short side of 320 px and cached. A missing list with `background_p > 0` is an error (deny).
- **LampCast** (after low light): a random temperature in the range; per-channel gains = black-body RGB at that temperature ÷ the RGB at 6,500 K, divided by their largest value so no channel brightens. Random draws use torch's random numbers like the other steps.
- The augmentation grid (`train/augment_grid.py`) shows both, for the team lead's one-time look.

### F. Background filter: `src/zen_glasses/data/backgrounds.py`
- `python -m zen_glasses.data.backgrounds --source datasets/backgrounds` → `splits/backgrounds_v1/kept.txt`, `counts.json` (seen, dropped for person, dropped for face, dropped for failed check, kept), and contact sheets of 100 thumbnails in `datasets/backgrounds/contact_sheets/` (not in git).
- Drops a photo if YOLO-World (prompt `person`, low confidence 0.1 so it errs towards dropping) finds a person, if YuNet finds a face (score 0.5), or if a photo cannot be opened or either model fails. If a model file fails its check, nothing is kept.
- After the hand review, the team lead deletes lines from `kept.txt` and runs `--recount`.

### G. Configs
- `configs/rung7.yaml`: SOP, head-camera augment with E's values, `extra_val` from C, `selection: mean`, the rung 5 winner's loss block (as rung 6). The model block still needs rung 6's winner: the header says so, and that copy is a config-only commit later.
- `configs/rung8.yaml`: `data_dir: datasets/core50/core50_128x128`, `label_rule: core50_object`, `init_from: runs/rung7`, splits `train`/`gallery`/`val`/`test` = `train.txt`/`teach.txt`/`check.txt`/`test.txt`, learning rates ten times lower than rung 7's, `extra_val` = SOP validation, `selection: mean`, no `loso_sessions`, search `subset: 1.0`.
- **Batches by session** (`data/sampler.py`): when an object's pictures come from several sessions, its K pictures come from K different sessions where possible. With one session (SOP) the old code path runs unchanged, so SOP batches stay identical.
- Fake twins `configs/fake_rung7.yaml` and `configs/fake_rung8.yaml` follow, so `make smoke`-style tests cover both.

### H. SageMaker (second picture package)
- **`job.validate_config`:** also allows `configs/rung7.yaml` (train, search, folds, seeds) and `configs/rung8.yaml` (train, search, seeds), only with exactly the `extra_val`, data folders and split lists above, and rung 8's `init_from: runs/rung7`.
- **Code package:** also carries `splits/core50_v1/{train,teach,check}.txt`, `sessions.json` and `splits/backgrounds_v1/kept.txt`; never `splits/core50_v1/test.txt` or `splits/pods_v1/`.
- **Extra package** (`launch build-extra`): CORe50 pictures from those three lists, the kept backgrounds, and optionally `runs/rung7/best.pt`. Names must start with `datasets/core50/core50_128x128/`, `datasets/backgrounds/` or be `runs/rung7/best.pt`. Refuses any picture of s3, s7 or s10, any `test.txt`, and anything under PODS. Extracted into the job's code folder.
- **Job settings:** an optional `extra-sha256` and a third input channel. Without it, rung 5 and 6 jobs run exactly as today (a test checks their request is unchanged).
- Uploading and starting jobs still need the team lead's yes each time; this task only builds the code.

### Documents
`docs/training-and-data.md` §4 and §5: about 2,000 background photos in total; CORe50's licence read on its official page; PODS layout. `docs/system.md` code folders, if it lists modules.

## Rules touched

- **Privacy:** background photos with a person or face are dropped before use or upload, and on a failed check; only the kept list and counts are saved; no pictures in git (`tests/test_repo_hygiene.py`).
- **Experiments:** draws with seed 0 committed before any score; test sessions and PODS never read by training, search, choice or upload (tests); check is validation only; new values fixed before the runs; SOP batches unchanged.
- **Speed targets:** "One ladder rung trains in under 3 hours": scoring the check each epoch adds about 3,000 queries against 500 gallery pictures. Measured once on the laptop with the stand-in model only; the real cost is unknown until a run.

## Constitution check

Documents first (spec links tags; §4 change in the same PR): pass. Tests first: pass (tasks list tests before code). Honest experiments: pass. Privacy: pass. Ladder first: this is ladder work. Simple: one new split key, no new framework.
