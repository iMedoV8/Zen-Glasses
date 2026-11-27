# Research: Move the prototype in

> **In short.** These are the small choices this move makes, each with its reason. The prototype's logic is otherwise copied unchanged.

## R1. Where the shared helpers go

- **Decision**: one module, `src/zen_glasses/common.py`, for the prototype's shared helpers (config loading, device, seed, crop listing, transforms, `embed_images`, `object_scores`). `recall_at_k` goes to `evaluate/metrics.py`, and `pk_batches` to `data/sampler.py`, because system.md §2 names those folders for them.
- **Rationale**: the helpers are used by training, evaluation, the video indexer and the lab app. Splitting them further now would be a redesign, not a move. `config.py` in system.md is reserved for the brain's settings, so it is not reused.
- **Alternatives**: spread the helpers over `data/`, `models/` and `perception/` (more moves and more imports, for no gain yet).

## R2. The video indexer goes in `perception/`, `last_seen` in `memory/`

- **Decision**: the prototype's `Memory` class becomes `perception/video_memory.py`. `last_seen` becomes `memory/last_seen.py`.
- **Rationale**: system.md §2 says "`memory` never loads models", and `Memory` loads the trained model and the detector. `last_seen` is a pure function over sightings.

## R3. A stand-in backbone for smoke and tests

- **Decision**: configs gain `backbone: {name, pretrained}`. The real config uses `vit_small_patch14_dinov2.lvd142m`, pretrained. `configs/fake.yaml` uses `vit_tiny_patch16_224` with `pretrained: false` and `image_size: 64`, built by timm with random weights. That needs no download, and the model still has `blocks` and `norm`, so the prototype's "unfreeze the last 2 blocks" code runs unchanged. Baselines A and B in smoke use the same stand-in. Every output of a non-pretrained backbone is labelled "stand-in (random weights)" in the score table.
- **Rationale**: RULES.md §5 says tests never download large weights, and the phase says smoke must not either. The DINOv2 download is about 90 MB.
- **Alternatives**: cache the DINOv2 weights in CI (it still downloads, and the cache is fragile); a hand-written tiny CNN (does not exercise the ViT unfreezing code).

## R4. Evaluation defaults to validation; scores go in the run folder

- **Decision**: `python -m zen_glasses.evaluate` takes `--split {val,test}`, with default `val`. Scores are written to `runs/<run>/summary.csv` and `runs/<run>/per_query.csv`. The lab app reads them from there.
- **Gallery per split**: when scoring `val`, the gallery holds the **train** sessions only, so a validation picture can never match itself, and baseline B's classifier is fitted on train only. When scoring `test`, the gallery holds train **and** validation sessions, as in the prototype. This is the same rule the training run already uses for its validation score.
- **Rationale**: RULES.md §3 says the test set is used once per rung, for the final number. The prototype scored the test session on every run. It also wrote to `results/`, which is tracked in git (small result tables are allowed there), so every smoke run would have changed tracked files.

## R5. A fixed fake config

- **Decision**: commit `configs/fake.yaml`, the prototype's `config.fake.yaml` plus the R3 backbone block and smoke-sized settings. `scripts/make_fake_data.py` no longer writes a config, and gains `--out` (default `data_fake/raw`) so a test can write into a temporary folder.
- **Rationale**: a config rewritten on every run is not repeatable, and it would leave the work tree dirty after `make smoke`.

## R6. Dependency licences

Confirmed from the installed package metadata and bundled licence files.

| Package | Licence | Note |
|---|---|---|
| torch | BSD-3-Clause | The wheel also declares Apache-2.0, Apache-2.0 with LLVM exception, BSD-2-Clause, BSL-1.0, ISC, MIT and Zlib for bundled code |
| torchvision | BSD-3-Clause | |
| timm | Apache-2.0 | |
| ultralytics | **AGPL-3.0** | Copyleft. Flag for the pull request |
| clip (ultralytics/CLIP, git) | **AGPL-3.0** | Copyleft. The pinned fork ships AGPL-3.0, so flag it as well |
| opencv-python | Apache-2.0 (OpenCV) / MIT (packaging) | |
| numpy | BSD-3-Clause | The wheel also declares 0BSD, MIT, Zlib and CC0-1.0 for bundled code |
| pandas, scikit-learn | BSD-3-Clause | |
| matplotlib | Matplotlib licence (PSF-based) | |
| pillow | MIT-CMU | |
| pyyaml | MIT | |
| streamlit | Apache-2.0 | |

Model weights used outside smoke: DINOv2 (Apache-2.0, Meta) and YOLO-World v2 weights (AGPL-3.0, Ultralytics). Both come from official sources on first real use.

## R7. PyTorch in CI

- **Decision**: in `pyproject.toml`, add an explicit `pytorch-cpu` index (`https://download.pytorch.org/whl/cpu`) and use it for `torch` and `torchvision` on Linux only (`sys_platform == 'linux'`). On macOS the normal PyPI wheels are used (with MPS).
- **Rationale**: the default Linux wheels pull several GB of CUDA libraries, which is slow in CI and wastes the 15-minute job budget. This is uv's documented way ([uv: Using uv with PyTorch](https://docs.astral.sh/uv/guides/integration/pytorch/)).

## R8. CI job for smoke

- **Decision**: a separate `smoke` job in `checks.yml` (CPU, 20-minute timeout), running `make setup` and then `make smoke`. Its steps are pinned the same way as the existing `python` job.
- **Rationale**: it keeps lint and the tests fast, and a smoke failure shows clearly as its own red check.

## R9. The `.gitignore` rule for `data/`

- **Decision**: change `data/` to `/data/`.
- **Rationale**: the unanchored rule also matched `src/zen_glasses/data/`, the data package required by system.md §2, so it would never have reached git. `/data/` still ignores the root dataset folder; the hygiene test case `data/raw/s1/bottle/clip1.mov` still passes.

## R10. Forcing the CPU for smoke

- **Decision**: `pick_device()` honours an environment variable `ZEN_DEVICE` (`cpu`, `mps` or `cuda`); without it, the prototype's picker is unchanged. `make smoke` sets `ZEN_DEVICE=cpu`.
- **Rationale**: the spec promises smoke runs on CPU on every machine (the same as CI), while normal training keeps using MPS or CUDA.

## R11. Lab uploads are deleted after indexing

The lab removes temporary videos on success or error to follow [RULES.md §2](../../RULES.md#2-privacy-and-security-never-break-these-if-a-task-seems-to-need-it-stop-and-ask).

## R12. The detector loads on first use

Memory loads the detector on the first detection request, as required by the [spec's edge cases](spec.md#edge-cases).
