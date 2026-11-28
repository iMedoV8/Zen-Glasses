# Tasks: Run on Python 3.13 (Kaggle)

- [x] T001 Run the existing test suite and `make smoke` on Python 3.13 (separate environment) after widening `requires-python`.
- [x] T002 `pyproject.toml` `requires-python = ">=3.11,<3.14"`; `uv lock`.
- [x] T003 `.python-version` = `3.12`.
- [x] T004 `.github/workflows/checks.yml`: job `python-313` ("tests on Python 3.13").
- [x] T005 `notebooks/train_rung.ipynb`: accept 3.11–3.13.
- [x] T006 Gate: `make check`, `make smoke`, `make security` on 3.12.
