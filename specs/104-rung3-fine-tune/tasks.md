---

description: "Task list for task 104: rung 3, fine-tuning the last 2 blocks"
---

# Tasks: Rung 3, fine-tuning the last 2 blocks

**Input**: [plan.md](plan.md) (design decisions 1–4), [spec.md](spec.md)

**Tests**: MANDATORY and first; each is seen to FAIL before its code. Existing test functions are not edited; new functions may be added to `tests/unit/test_config_check.py`.

## Phase 1: Tests first

- [x] T001 [P] `tests/unit/test_schedule.py`: with an optimiser of two groups (lr 1e-3 and 1e-5), `batches_per_epoch` 10, `epochs` 5, cosine with 1 warm-up epoch: factor 0.1 at step 0; 1.0 at step 10; 0.5 at step 30 (halfway through the 40 cosine steps); exactly 0.0 at step 50 (the last planned step); the two groups keep a 100:1 ratio throughout; constant gives 1.0 at every step; `warmup_epochs: 0` starts at 1.0.
- [x] T002 [P] `tests/unit/test_autocast.py`: `autocast_context(torch.device("cpu"), "bf16")` returns a null context and reports that bf16 was skipped; `"none"` returns a null context without the report.
- [x] T003 New functions in `tests/unit/test_config_check.py`: `training.schedule` optional (a config without it is accepted); `kind` must be `constant` or `cosine`; `cosine` needs `warmup_epochs` int ≥ 0; `mixed_precision` optional and, when present, must be `none` or `bf16`.
- [x] T004 `tests/pipeline/test_rung3_fake.py`: train from a copy of `configs/fake_rung3.yaml` pointed at tiny `tmp_path` data (CPU, stand-in, `image_size` 32, 3 epochs, cosine with 1 warm-up epoch): `log.csv` has `lr_head`, and its value is lower at the last epoch than at epoch 1; `metadata.json` records the schedule.

Run all four; see them FAIL.

## Phase 2: Code

- [x] T005 `src/zen_glasses/train/schedule.py` (plan decisions 1–2).
- [x] T006 `check_config` additions (decision 4); `configs/rung0.yaml` gets `schedule: {kind: constant}` written out. No existing test file is edited.
- [x] T007 `src/zen_glasses/train/runner.py`: scheduler and autocast (decision 3); optimiser groups unchanged (head at `lr.head`, trainable backbone at `lr.backbone`, frozen weights left out).
- [x] T008 [P] `configs/rung3.yaml` (spec FR-005) and `configs/fake_rung3.yaml`.

## Phase 3: Polish

- [x] T009 `docs/README.md`: one line for rung 3. Run `make format`, `make check`, `make smoke` (wall time), `make security`, and by hand `make smoke` then `train --config configs/fake_rung3.yaml`. Report exact results. Do not commit.
