---

description: "Task list for task 103: rung 0, training from scratch"
---

# Tasks: Rung 0, training from scratch

**Input**: [plan.md](plan.md) (design decisions 1–7), [spec.md](spec.md)

**Tests**: MANDATORY and first; each new test is seen to FAIL before its code. Existing test functions are not edited; new functions may be added to `tests/unit/test_config_check.py`.

---

## Phase 1: Tests first

- [x] T001 [P] [US3] `tests/unit/test_random_miner.py`: on a hand-made batch (labels [0,0,1,1,2,2], unit vectors), `random_triplet_loss` with a seeded generator: same seed gives the same loss; with the positives identical to their anchors and the negatives orthogonal, margin 0.2, the loss is 0; with negatives equal to anchors it is above 0; a label with a single picture is skipped, not an error. Expose the drawn triplets (for example a `return_triplets=True` flag or a helper `draw_random_triplets`) and assert every positive shares the anchor's label and is not the anchor, and every negative has another label.
- [x] T002 [P] [US1] `tests/unit/test_should_stop.py`: `should_stop([0.1, 0.2, 0.2, 0.2, 0.2], 3)` is true; `([0.1, 0.2, 0.19, 0.21], 3)` false; `(..., None)` always false.
- [x] T003 [P] [US2] (Regression test: it may pass at once, because it checks existing working code; record its first run as "passed, baseline") `tests/unit/test_one_batch.py::test_model_learns_one_batch_by_heart`: seed 0, a tiny `EmbeddingModel` (`resnet18`, random weights, `image_size` 32, `unfreeze_blocks: all`, `embed_dim` 16) or a smaller local stand-in module, a fixed batch of P = 4 × K = 4 random tensors, Adam lr 1e-2, `batch_hard_triplet_loss` margin 0.2, 200 steps: final loss below 10% of the first. Under 20 s on CPU.
- [x] T004 [US1] [US3] In `tests/unit/test_config_check.py`, change **only** the existing parametrize row `(("training", "miner"), "random", r"training\.miner.*not built yet.*103")` to `(("training", "miner"), "semi_hard", r"training\.miner")`, so an unsupported miner is still refused (the orchestrator authorised this one edit). Then add new functions: `miner: random` accepted; `augment: standard` accepted and `head_camera` refused with "not built yet" and "109"; `patience` null or int ≥ 1; `batches_per_epoch` null or int ≥ 1.
- [x] T005 [US1] `tests/pipeline/test_fine_tune_layouts.py` (CPU, stand-in, `image_size` 32, tiny random JPEGs in `tmp_path`): fine-tuning on session data and on a split-file set (SOP-style names, `eval_protocol` leave-one-out) both finish, writing `log.csv` and `curves.png`, and `metadata.json` with split fingerprints. With a scripted validation sequence (monkeypatch the scorer to return 0.5, 0.4, 0.4, 0.4, 0.4 …) and `patience: 2`, training stops after epoch 3 with `best.pt` from epoch 1 (`test_early_stopping_stops_and_keeps_best`). `test_train_tune_on_validation_fine_tune`: with a test split present, any test-picture open raises and training still finishes. The split-file run skips the threshold and galleries and logs that.

Run them; see T001, T002, T004 and T005 FAIL (T003 is the baseline regression test).

## Phase 2: Code

- [x] T006 [US3] `models/losses.py`: `random_triplet_loss` (plan decision 2).
- [x] T007 [US1] [US3] `common.py`: config-check additions (decisions 3–5) and `train_transform(size, kind="standard")` per decision 3; update callers.
- [x] T008 [US1] `train/runner.py`: `list_split`, the shared validation scorer (decision 1; move or reuse task 102's code, so frozen rungs and fine-tuning use one function), miner choice, `should_stop`, full-pass epochs, `curves.png`, and session-only extras (decisions 4–7). Keep `make smoke` output lines.
- [x] T009 [P] [US1] `configs/rung0.yaml` (spec FR-007, with a comment on the 1e-3 backbone rate) and `configs/fake_rung0.yaml` (fake session data, `stand_in`, `miner: random`, `patience: 2`, small epochs). Switch `configs/fake.yaml` and `configs/prototype.yaml` to `augment: standard`.

## Phase 3: Polish

- [x] T010 `docs/README.md`: one line on rung 0 (fake twin now, SOP config later). Run `make format`, `make check`, `make smoke` (wall time), `make security`, and by hand `make smoke` then `train --config configs/fake_rung0.yaml`. Report exact results. Do not commit.
