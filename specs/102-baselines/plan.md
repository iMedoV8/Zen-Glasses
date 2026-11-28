# Implementation Plan: Rungs 1 and 2, and the frozen model package

**Branch**: `task/102-baselines` (stacked on `task/101-model-parts`) | **Date**: 2026-11-28 | **Spec**: [spec.md](spec.md)

## In short

We add a split-file reader next to the session reader. Then two new methods for the one training command: frozen nearest-neighbour (rung 1) and linear probe (rung 2), sharing a fingerprint cache. Then a writer for model packages, and a loader that checks the checksum. Fake-data configs prove it all in tests now. The SOP configs are ready for when the split files land.

## Technical Context

**Language/Version**: Python 3.12, `uv` · **Primary Dependencies**: torch, timm, numpy (present). No new dependency.
**Storage**: `runs/<run>/` (`metadata.json`, `scores.json`, `cache/<split>-<model>-<fingerprint>.npz`); `artifacts/<name>/` (`model.safetensors`, `manifest.json`); both git-ignored
**Testing**: pytest with the `stand_in` backbone and tiny fake data in `tmp_path` (session layout, and a split-file layout with SOP-style names)
**Target Platform**: macOS / Linux CPU; Kaggle or Colab GPU for SOP · **Project Type**: Python package
**Performance Goals**: new tests under 1 minute in total · **Constraints**: no network; test split never opened; the brain (`perception/`, `memory/`, `models/`) never imports `train/`, `data/`, `evaluate/`, `export/`

## Constitution Check

| Principle | Status |
|---|---|
| I. Docs are the source | Pass: manifest fields from system.md §3.5; rungs from training-and-data.md §2.2 |
| II. Tests first | Pass: tests listed before code in tasks.md |
| III. Honest experiments | Pass: validation only; test never opened (tested); cache keyed by split fingerprint; run record; rung 2 caveat printed |
| IV. Privacy | Pass: no data or weights in git; `artifacts/` ignored |
| V. Ladder first | Pass |
| VI. Simple | Pass: two small method functions, one reader, one package module |

## Privacy and security: rules touched

| Rule | Touch | Response | Test |
|---|---|---|---|
| Downloads and licences: checksums | Model packages are loaded by the brain | `load_package` verifies sha256 before `torch.load(weights_only=True)`; refuses on mismatch | `test_security_upload_checks_package_checksum` |
| Think like an attacker: hostile paths | Split files list paths | Only relative paths inside `data_dir`; `..` and absolute paths refused | `test_split_file_rejects_paths_outside_dataset` |
| Nothing personal in git | `artifacts/` | Ignored; hygiene test case added | hygiene test |

**Second review needed**: no.

## Experiment integrity

| Question | Answer |
|---|---|
| Rungs | 1 (frozen DINOv2 + nearest neighbour) and 2 (linear probe) |
| Splits | SOP: `splits/sop_v1/train.txt`, `val.txt` (class-disjoint, made by task 201). Fake: sessions |
| Test leakage | Rungs 1–2 never open test pictures; `test_train_tune_on_validation` monkeypatches image loading and fails if a test path is touched |
| Seeds and config | `configs/rung1.yaml`, `configs/rung2.yaml`; probe seed in `probe.seed` |
| Metrics | Validation Recall@1 and Recall@5 (MAP@R and intervals come with the evaluation toolkit, task 202) |
| Baseline | Rung 1 is the baseline for everything above it |

## Performance: targets touched

None of RULES.md §4. SOP feature caching is about an hour on a laptop (training-and-data.md §3.3) and runs once per model.

## Design decisions

1. **Config**: `method` ∈ {`fine_tune` (default), `frozen_knn`, `linear_probe`}. `training` is required only for `fine_tune`, and `model` only for `fine_tune` (frozen methods use the backbone as-is). `probe`: `{epochs, lr, weight_decay, batch_size, seed}`, required for `linear_probe`. `eval_protocol` ∈ {`gallery`, `leave_one_out`}, optional. `label_rule: sop_product`, required when any split is a file path. `objects` is required only for session-layout data. `splits.test` is optional for frozen methods.
2. **Reader**: `data/splits.py` `read_split_file(path, data_dir, label_rule) -> list[Crop]`, with `Crop.session` set to the split name. `common.list_split(cfg, name)` returns crops from either layout, so the runners do not care which.
3. **Fingerprints for split files**: in the run record, a split given as a file is fingerprinted by the sha256 of the file itself (task 101's R5 said so). The pictures are not touched for the record.
4. **Rung 1**: frozen backbone in eval mode. Fingerprints are the backbone output, L2-normalised. The `gallery` protocol uses `object_scores` from the prototype, and `leave_one_out` uses cosine similarity with the diagonal masked. Queries whose product has no other picture are dropped and counted.
5. **Rung 2**: a linear layer on train fingerprints, trained with cross-entropy and AdamW on `probe` settings and a fixed seed, full-batch or mini-batch. Gallery protocol: the probe's logits rank the items. Leave-one-out: the L2-normalised logits are the fingerprints (spec gap note).
6. **Cache**: `runs/<run>/cache/<split>-<backbone>-<split fingerprint 12 chars>.npz` with `emb`, `labels`, `paths`.
7. **Package**: `export/package.py` `write_package(folder, *, name, kind, trained_by, model_state, dim, threshold, threshold_rule, source_run)`. `models/package.py` `load_package(folder, device) -> (TorchEmbedder, manifest)`, which verifies the sha256 first. **Rung 2 on leave-one-out (decision 5) stands as written**: the L2-normalised probe logits are the fingerprints, with the caveat saved; baseline B's class-probability ranking only applies to known items (the `gallery` protocol). `python -m zen_glasses.export --config C [--out artifacts/dinov2-frozen]` exports the frozen backbone of a rung 1 run. It refuses if that run has no `scores.json`, and takes the threshold from the run's validation scores (prototype rule; `threshold_rule: "p5_correct_val"`). Weights are saved as `model.safetensors` (training-and-data.md §3.4), with the `safetensors` library (Apache-2.0; already installed through timm, now listed in `pyproject.toml` by the orchestrator). Loading uses `safetensors.torch.load_file`, which never runs code from the file.
8. **Leave-one-out Recall@K**: implemented in `evaluate/metrics.py` as `recall_at_k_leave_one_out(emb, labels, ks)`. The data worker's toolkit (task 202) may replace it later with the same result.

## Test levels used

- Unit: config check for the new keys; split reader (labels, missing file, `..`); leave-one-out Recall@K on a hand-made set; package write and load, plus a tamper test.
- Pipeline: rung 1 and rung 2 on fake session data, and on a fake split-file set, through `train(cfg, run_dir)`; cache reuse; test split never opened.
- Existing tests and `make smoke` unchanged.

## Who does what

Spec-kit and review: orchestrator. Implementation: Codex CLI (`gpt-6.2-sol`, high). Gate, commit, PR and merge: orchestrator.

## Project Structure

```text
src/zen_glasses/
├── common.py              # check_config: method, probe, eval_protocol, label_rule, split files; list_split
├── data/splits.py         # new: read_split_file, sop_product label rule, path safety
├── evaluate/metrics.py    # + recall_at_k_leave_one_out
├── train/
│   ├── runner.py          # dispatch on method; fine_tune unchanged
│   └── frozen.py          # new: run_frozen_knn, run_linear_probe, fingerprint cache
├── models/package.py      # new: load_package (checksum, Embedder)
└── export/                # new: __init__.py, __main__.py, package.py (write_package, export frozen)
configs/rung1.yaml, rung2.yaml          # SOP + dinov2_small
configs/fake_rung1.yaml, fake_rung2.yaml   # session-layout fake data + stand_in (used in tests and by hand)
tests/unit/test_split_files.py, test_leave_one_out.py, test_package.py
tests/pipeline/test_frozen_rungs.py
.gitignore (+ artifacts/), tests/test_repo_hygiene.py (+ "artifacts/dinov2-frozen/manifest.json")
```
