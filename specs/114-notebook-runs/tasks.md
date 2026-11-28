# Tasks: Run the ladder in Kaggle, Colab and on the Legion laptop

## Phase 1: Tests (see them fail)

- [ ] T001 [P] `tests/unit/test_mixed_precision.py`: with `torch.cuda.is_bf16_supported` patched to return False for `including_emulation=False`, `autocast_context(torch.device("cuda"), "bf16")` returns a null context and `True` (skipped); patched True, it returns a `torch.autocast` and `False`; on `cpu` it is skipped as before.
- [ ] T002 [P] `tests/test_notebooks.py`: both notebooks exist and parse; no cell has outputs or an execution count; no text matches `ghp_`, `github_pat_` or `x-access-token:[^{]`; every code cell compiles after dropping lines that start with `%` or `!`; the pins in `train_rung.ipynb` equal the versions in `uv.lock`; `timing.ipynb` names `vit_small_patch16_dinov3.lvd1689m`.

## Phase 2: Code

- [ ] T003 `src/zen_glasses/train/schedule.py`: bf16 only when `torch.cuda.is_bf16_supported(including_emulation=False)`.
- [ ] T004 [P] `notebooks/timing.ipynb` (User Story 1).
- [ ] T005 [P] `notebooks/train_rung.ipynb` (User Story 2).

## Phase 3: Documents

- [ ] T006 README "Training in a notebook" and "Training on the Legion laptop"; Decision 11; `docs/system.md` §2 tree; `docs/quick-tests/training-time.md` points to the notebook.

## Phase 4: Gate

- [ ] T007 `make check`, `make smoke`, `make security`.
