# Feature Specification: Run on Python 3.13 (Kaggle)

**Feature Branch**: `task/115-python-313` · **Feature folder**: `specs/115-python-313` · **Created**: 2026-11-28 · **Status**: Draft

**Input**: The team lead, 2026-11-28: "Yes, do the 3.13 fix." Kaggle notebooks now run Python 3.13 (seen in the timing run's log: `/usr/local/lib/python3.13/`), and `pyproject.toml` allowed only 3.11 and 3.12, so `pip install -e .` in `notebooks/train_rung.ipynb` would refuse to install our package there.

## In short

Allow Python 3.13 next to 3.11 and 3.12, prove the whole test gate passes on 3.13, and keep it passing with a CI job. Development stays on 3.12 (`.python-version`), so nothing changes for the team's laptops.

## User Scenarios & Testing *(mandatory)*

1. **Given** a Kaggle notebook with Python 3.13, **When** `train_rung.ipynb` installs our package, **Then** it installs (no "requires a different Python" error) and the notebook's own Python check accepts 3.13.
2. **Given** a pull request, **When** CI runs, **Then** a job "tests on Python 3.13" runs `make setup` and `make check` on 3.13; the required job "lint, format, tests" keeps its name and stays on 3.12.

## Requirements *(mandatory)*

| Requirement | Defined in | Shown to be met by |
|---|---|---|
| `train-ladder` | [docs/requirements.md](../../docs/requirements.md) | The rungs can be installed where they run (Decision 11) |

- **FR-001**: `requires-python = ">=3.11,<3.14"`; `uv.lock` re-resolved. The pinned training packages (timm 1.0.31, optuna 5.1.0, pytorch-metric-learning 3.0.4, safetensors 0.8.0) are the same for 3.12 and 3.13.
- **FR-002**: `.python-version` = `3.12` so local work and the main CI job keep 3.12.
- **FR-003**: CI job `python-313` with `UV_PYTHON: "3.13"`.
- **FR-004**: `notebooks/train_rung.ipynb` accepts 3.11–3.13.

## Success Criteria *(mandatory)*

- **SC-001**: On Python 3.13.15 locally: 373 tests pass and `make smoke` passes. On 3.12: unchanged (373 pass).
