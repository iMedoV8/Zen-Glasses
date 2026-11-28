# Implementation Plan: Shared model parts and the training runner

**Branch**: `task/101-model-parts` | **Date**: 2026-11-28 | **Spec**: [spec.md](spec.md)

**Input**: Feature specification from `specs/101-model-parts/spec.md`

## In short

We split the prototype's model into named parts: a backbone builder that knows three names, the head from the docs, and an `Embedder` wrapper. We add a config check that runs every time a config is loaded, and a run-record writer. The training run becomes a function the command and the tests both call. We know it works when the new tests (config check, parts, Embedder, repeatable runs) pass with no network, and `make check` and `make smoke` stay green.

**Words used here**: see the spec's list.

## Summary

The only behaviour change for existing runs is the head: Linear → BN → ReLU → Linear, as in the docs, instead of the prototype's Linear → GELU → Linear (research R3). Everything else either refactors code without changing what it does, or adds checks and records.

## Technical Context

**Language/Version**: Python 3.12, `uv`

**Primary Dependencies**: torch, timm, numpy, pyyaml (all present). No new dependency.

**Storage**: `runs/<run>/` (ignored): `metadata.json`, `best.pt`, `log.csv`, galleries, as today

**Testing**: pytest, with the `stand_in` backbone and tiny fake crops made in `tmp_path`

**Target Platform**: macOS (MPS) and Linux CPU (CI); Kaggle/Colab GPU later

**Project Type**: Python package

**Performance Goals**: all new tests together under 1 minute on CPU; `make smoke` under 5 minutes

**Constraints**: no network in tests; existing tests unchanged; the brain folders (`perception/`, `memory/`) must not import training folders (`train/`, `data/`, `evaluate/`), as system.md §2 says

**Scale/Scope**: about 6 source files touched, 4 new test files

## Constitution Check

| Principle | Check | Status |
|---|---|---|
| I. Documents are the source of truth | Head, backbone names and the `Embedder` follow training-and-data.md §2.1 and system.md §2 | Pass |
| II. Tests first | New tests are written and seen failing before each part; existing tests untouched | Pass |
| III. Honest experiments | Run record with split fingerprints; repeatability test; no rung numbers made here | Pass |
| IV. Privacy | No data or weights; tests offline | Pass |
| V. Ladder first | This is ladder groundwork | Pass |
| VI. Simple and plain | Config stays a dict with one check function, not a class tree | Pass |

## Privacy and security: rules touched

| Rule (RULES.md section 2) | How this change touches it | Response in this design | Test that covers it |
|---|---|---|---|
| Downloads and licences | `dinov2_small` downloads weights on first real use | Only from timm's official source; tests and smoke use `stand_in` or random `resnet18` | `test_backbones_build_without_network` |
| Hostile model file | `best.pt` loading | Keep `torch.load(..., weights_only=True)` | Code review |

**Second review needed**: no.

## Experiment integrity

| Question | Answer |
|---|---|
| Ladder rung(s) this task adds or changes | None. It is the runner every rung uses |
| Datasets and splits used | Fake data (sessions s1, s2 train; s3 val; s4 test), unchanged |
| Can any test image leak into training or tuning? | No change: training reads train, chooses on val. The run record fingerprints all three splits, so a changed split shows |
| Seeds and config | `training.seed` in the config; `set_seed` before building the model and the sampler |
| Metrics reported | Validation Recall@1 per epoch, as today |
| Baseline to beat | None (no numbers reported) |

## Performance: targets touched

None of RULES.md §4. Nothing runs live, and the runner does the same work per step as before.

## Test levels used

- Unit: config check (`tests/unit/test_config_check.py`), backbones and trainable parts (`test_backbones.py`), head (in the same file), `Embedder` (`test_embedder.py`).
- Pipeline: `tests/pipeline/test_repeat_run_records.py` trains the stand-in twice on tiny fake crops in `tmp_path` and compares; it also checks the metadata fields and the split fingerprints.
- Existing: `test_backbone.py`, `test_data_fake_set.py`, hygiene, and `make smoke`, all unchanged.

## Who does what

| Part | Done by | Brief or review |
|---|---|---|
| Spec, plan, tasks | Orchestrator (Claude Code) | Seen by the team lead before implementing |
| Implement tasks.md | Codex CLI (`gpt-6.2-sol`, high) through `codex-delegate` | Brief by the orchestrator; no commit |
| Review, gate, commit, PR | Orchestrator | Re-runs `make check`, `make smoke`, `make security` |

## Project Structure

```text
src/zen_glasses/
├── common.py               # + check_config(cfg), called by load_config (shared; no training imports)
├── models/
│   ├── backbones.py        # new: BACKBONES name map, build_backbone, set_trainable
│   ├── embedding.py        # head (ProjectionHead), EmbeddingModel, load_trained (checkpoint has everything)
│   ├── embedder.py         # new: Embedder protocol + TorchEmbedder
│   └── losses.py           # unchanged
├── train/
│   ├── runner.py           # main() → train(cfg, run_dir=None) -> Path; uses the new parts
│   └── records.py          # new: write_run_metadata, split_fingerprint
├── evaluate/baselines.py   # uses build_backbone / load_trained
└── perception/video_memory.py  # uses load_trained (checkpoint-only)
app/app.py                  # uses build_backbone / load_trained
configs/fake.yaml, configs/prototype.yaml   # new model/training shape (data-model.md)
tests/unit/test_config_check.py, test_backbones.py, test_embedder.py
tests/pipeline/test_repeat_run_records.py
```

**Structure decision**: `check_config` lives in `common.py`, because `perception/` (brain) loads configs too and must not import `train/` (research R2). `models/` is shared by training and the brain, so `Embedder`, the backbones and the head live there.
