# Implementation Plan: Run the ladder in Kaggle, Colab and on the Legion laptop

**Branch**: `task/114-notebook-runs` | **Date**: 2026-11-28 | **Spec**: [spec.md](spec.md)

## In short

Two notebook files, one test file for them, one condition changed in `train/schedule.py` with its test, and README and decision text. No new dependency.

## Technical Context

Python 3.12; notebooks are plain `.ipynb` JSON written without outputs; tests read them with the standard `json` module (no `nbformat` dependency). PyTorch CUDA wheels for torch 2.15.0 exist for `cu132` and `cu134` (checked on download.pytorch.org, 2026-11-28).

## Constitution Check

| Principle | Check | Status |
|---|---|---|
| II. Tests first | Notebook and bf16 tests seen failing first | Pass |
| III. Honest experiments | Each run records its device, versions and whether bf16 was skipped; the notebook prints the commit | Pass |
| IV. Privacy | Token read from the service's secret store and removed from the clone; no outputs committed; only SOP or random pixels uploaded | Pass |
| VI. Simple | Notebooks call the existing commands; no new framework | Pass |

## Privacy and security: rules touched

| Rule (RULES.md §2) | Touch | Response | Test |
|---|---|---|---|
| Nothing personal or secret in git | Notebooks could carry outputs or a token | Committed without outputs; token only from secrets, removed from `.git/config` after cloning | `tests/test_notebooks.py` |
| Cloud on request | SOP goes to a notebook service | Allowed by training-and-data §7 (SOP only) | Review |
| Downloads and licences | Notebook installs pinned packages from PyPI | Versions equal `uv.lock` | `tests/test_notebooks.py` |

## Experiment integrity

No change to splits, seeds or metrics. On a GPU without native bf16, runs train in full precision; the existing `bf16_skipped` record says so, so a rung run in two places stays comparable.

## Performance

Speed target "one rung trains in under 3 hours" is measured by `notebooks/timing.ipynb`; numbers go into `docs/quick-tests/training-time.md` when the team lead runs it.

## Project Structure

```text
notebooks/timing.ipynb, notebooks/train_rung.ipynb   # new
src/zen_glasses/train/schedule.py                    # native-bf16 check
tests/test_notebooks.py, tests/unit/test_mixed_precision.py   # new
docs/README.md, docs/design.md (Decision 11), docs/system.md (§2), docs/quick-tests/training-time.md
```
