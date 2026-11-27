# Implementation Plan: Move the prototype in

**Branch**: `task/001-move-prototype` | **Date**: 2026-11-27 | **Spec**: [spec.md](spec.md)

**Input**: Feature specification from `specs/001-move-prototype/spec.md`

## In short

We copy the prototype's eight Python files, its fake-data script and its lab app into the package folders of `docs/system.md` §2. We rename the imports and leave the logic as it is. We add tests for the four core pieces and a `make smoke` command that runs the whole pipeline on fake pictures with a tiny randomly initialised model, so nothing is downloaded. We know it works when `make check`, `make smoke` and `make security` pass locally and in CI.

**Words used here**: see the spec's list. Also: **wheel**, a ready-built library package that `uv` downloads; **CPU-only wheel**, the smaller build of PyTorch without GPU support, used in CI.

## Summary

This is a move with four small, rule-driven changes. Each one is listed in [research.md](research.md):

1. A configurable backbone (`backbone.name`, `backbone.pretrained`), so smoke can use a random stand-in.
2. Evaluation defaults to the validation split. The test split needs `--split test`.
3. Evaluation scores go into the run folder, not the tracked `results/` folder.
4. A fixed, committed `configs/fake.yaml`, instead of the fake-data script rewriting a config each time.

Run metadata (`metadata.json`) is added to every training run.

## Technical Context

**Language/Version**: Python 3.12 (project range 3.11–3.12), run through `uv`

**Primary Dependencies**: torch, torchvision, timm, ultralytics (YOLO-World), opencv-python, numpy, pandas, scikit-learn, matplotlib, pillow, pyyaml, streamlit, clip (git, needed by YOLO-World text prompts). Licences are in [research.md §R6](research.md#r6-dependency-licences).

**Storage**: files only. Crops go in `data_fake/` or `data/`, and run outputs in `runs/<run_name>/`. Both are git-ignored.

**Testing**: pytest (unit tests in `tests/unit/`, one pipeline test in `tests/pipeline/`), plus `make smoke`

**Target Platform**: macOS (Apple Silicon, MPS) for the team, Ubuntu CPU in CI

**Project Type**: Python package plus command-line modules, and a Streamlit lab app

**Performance Goals**: `make smoke` under 5 minutes on CPU

**Constraints**: no weight download in tests or smoke; no data, weights or runs in git

**Scale/Scope**: about 1,100 prototype lines moved; 4 unit-test files, 1 pipeline test

## Constitution Check

| Principle | Check | Status |
|---|---|---|
| I. Documents are the source of truth | Follows the system.md §2 layout and folder rules. AGENTS.md "Package layout" row becomes Decided, as Phase 1.2 says | Pass |
| II. Tests first | Unit tests are written and seen failing (import error, then wrong-answer stubs) before each module is moved | Pass |
| III. Honest experiments | Evaluation defaults to validation; metadata.json per run; the stand-in is labelled as one | Pass |
| IV. Privacy | Nothing copied from `weights/`, `runs/`, `data*/`, `results/`; hygiene test extended (stronger only) | Pass |
| V. Ladder first | This task is the ladder's foundation | Pass |
| VI. Simple and plain | Logic copied, not redesigned; one shared `common.py` instead of new abstractions | Pass |

Re-checked after design: still passes. No violations, so there is no complexity table.

## Privacy and security: rules touched

| Rule (RULES.md section 2) | How this change touches it | Response in this design | Test that covers it |
|---|---|---|---|
| Nothing personal or secret in git | The prototype folder holds 338 MB of weights, 87 MB of runs, fake videos and crops | Copy only `.py` files and the lab app; outputs go to ignored folders; detector weights go in the ignored `weights/` folder | `tests/test_repo_hygiene.py` (gains `weights/yolov8s-worldv2.pt` and `data_fake/walkthrough.mp4` cases); `make security` |
| Downloads and licences | New dependencies; YOLO-World and DINOv2 weights are downloaded from their official sources on first real use | Licences recorded (R6); AGPL-3.0 of `ultralytics` flagged in the PR; `uv.lock` pins every version, including the clip git commit | Read in review; `uv sync --locked` in CI |
| Think like an attacker: hostile model file | `torch.load` of a checkpoint | Keep the prototype's `weights_only=True` | Code review |

**Second review needed**: no. No faces, forget or cloud.

## Experiment integrity

| Question | Answer |
|---|---|
| Ladder rung(s) this task adds or changes | None. It moves the prototype's fine-tuning run (DINOv2-small, last 2 blocks, batch-hard triplet) and baselines A and B unchanged. Rungs are tasks 101 onward |
| Datasets and splits used | Fake data only: sessions s1, s2 train; s3 validation; s4 test (split by session, as the prototype does) |
| Can any test image leak into training or tuning? | Training already uses train sessions and chooses its checkpoint and threshold on validation. Evaluation now defaults to validation; test needs `--split test`. Smoke never scores test |
| Seeds and config | `configs/fake.yaml` (seed 42), `configs/prototype.yaml` (the prototype's real config). `metadata.json` saves config, seed, commit, versions and device |
| Metrics reported | Recall@1, Recall@5 and lookalike Recall@1, as the prototype does (no intervals yet; bootstrap intervals come with the data worker's evaluation toolkit, Phase 2.3) |
| Baseline to beat | None. Smoke scores from the stand-in mean nothing and are labelled "stand-in" |

## Performance: targets touched

| Target | Why this change can affect it | Measurement | Baseline | Budget |
|---|---|---|---|---|
| None of RULES.md §4 | No live view, reminder, voice or rung run is built here | — | — | — |
| `make smoke` runtime (Phase 1.2 goal, not a RULES.md target) | Fake data size, image size and epochs decide it | `time make smoke` locally and the CI step time | to measure first | under 5 minutes on CPU |

## Test levels used

- Unit: P × K sampler, batch-hard triplet loss, Recall@K, `last_seen`; also the backbone builder makes a stand-in without network access.
- Pipeline: `test_data_fake_set` makes a tiny fake set in a temporary folder and checks its layout. `make smoke` runs the full pipeline in CI.
- Hygiene: the existing repository test, with two extra ignore cases.

## Who does what

| Part | Done by | Brief or review |
|---|---|---|
| Spec, plan, tasks | Orchestrator (Claude Code) | Seen by the team lead before implementing |
| Implement tasks.md | Codex CLI (`gpt-6.2-sol`, high effort) through the `codex-delegate` relay | Brief written by the orchestrator; Codex does not commit |
| Review, local gate, commit, PR | Orchestrator | Reads the diff, re-runs `make check`, `make smoke`, `make security` |
| Pull request review | A teammate | GitHub review |

## Project Structure

### Documentation (this feature)

```text
specs/001-move-prototype/
├── spec.md
├── plan.md            # this file
├── research.md        # the small decisions, with reasons
├── data-model.md      # crop, run folder, sighting
├── quickstart.md      # how to check the feature by hand
├── contracts/cli.md   # the commands and their options
└── tasks.md           # made by /speckit-tasks
```

### Source code (repository root)

Where each prototype file goes:

| Prototype file | New place | What moves |
|---|---|---|
| `src/common.py` | `src/zen_glasses/common.py` | config loading, device, seed, `Crop` listing, transforms, `embed_images`, `object_scores` |
| `src/common.py` (`recall_at_k`) | `src/zen_glasses/evaluate/metrics.py` | Recall@K |
| `src/train.py` (`pk_batches`) | `src/zen_glasses/data/sampler.py` | P × K sampler |
| `src/crop.py` | `src/zen_glasses/data/crop.py` | video or picture → crops (detector or centre crop) |
| `src/detect.py` | `src/zen_glasses/perception/detect.py` | YOLO-World `Detector`, `square_crop`, `iter_video_frames` |
| `src/model.py` | `src/zen_glasses/models/embedding.py` and `models/losses.py` | backbone builder, `EmbeddingModel`, `load_trained`; `batch_hard_triplet_loss` |
| `src/train.py` | `src/zen_glasses/train/runner.py` (+ `train/__main__.py`) | the training run, plus new `metadata.json` |
| `src/embed_animation.py` | `src/zen_glasses/train/animation.py` | "watch it learn" |
| `src/evaluate.py` | `src/zen_glasses/evaluate/baselines.py` (+ `evaluate/__main__.py`) | baselines A, B and ours |
| `src/memory.py` (`Memory`) | `src/zen_glasses/perception/video_memory.py` | video indexer: loads the model and detector, so not in `memory/` |
| `src/memory.py` (`last_seen`) | `src/zen_glasses/memory/last_seen.py` | pure function |
| `scripts/make_fake_data.py` | `scripts/make_fake_data.py` | gains `--out`; stops writing a config |
| `app/app.py` | `app/app.py` | imports from `zen_glasses`; reads scores from the run folder |
| `config.yaml`, `config.fake.yaml` | `configs/prototype.yaml`, `configs/fake.yaml` | plus a `backbone:` block |

```text
src/zen_glasses/
├── __init__.py
├── common.py
├── data/      __init__.py, crop.py, sampler.py
├── models/    __init__.py, embedding.py, losses.py
├── train/     __init__.py, __main__.py, runner.py, animation.py
├── evaluate/  __init__.py, __main__.py, baselines.py, metrics.py
├── perception/__init__.py, detect.py, video_memory.py
└── memory/    __init__.py, last_seen.py
configs/       prototype.yaml, fake.yaml
scripts/       make_fake_data.py
app/           app.py
tests/
├── test_repo_hygiene.py      # existing; two ignore cases added
├── unit/      test_sampler.py, test_triplet_loss.py, test_recall_at_k.py, test_last_seen.py, test_backbone.py
└── pipeline/  test_data_fake_set.py
```

**Structure decision**: the system.md §2 layout. Folders for later tasks (`export/`, `enrolment/`, `reminders/`, `assistant/`, `video/`, `api/`, `config.py`) are **not** made now. `common.py` is the one file outside the listed layout; it holds the prototype's shared helpers and is recorded in research R1.

Build and tooling changes: `pyproject.toml` gets the dependencies, a hatchling build of `src/zen_glasses`, `package = true`, and the PyTorch CPU index for Linux only. The `Makefile` gets `smoke`. `checks.yml` gets a `smoke` job. `.gitignore` changes one rule: `data/` becomes `/data/`, so it still ignores the root dataset folder but no longer hides the source package `src/zen_glasses/data/` (research R9). AGENTS.md changes the Package layout row to "Decided" and adds `make smoke` under Commands. `docs/README.md` or a short section in the root README gets the commands from [quickstart.md](quickstart.md).
