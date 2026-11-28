---

description: "Task list for task 102: rungs 1 and 2, and the frozen model package"
---

# Tasks: Rungs 1 and 2, and the frozen model package

**Input**: [plan.md](plan.md) (design decisions 1–8), [spec.md](spec.md)

**Tests**: MANDATORY and first. Each new test is seen to FAIL before its code. Existing tests are not edited, except that `tests/test_repo_hygiene.py` gains one `MUST_BE_IGNORED` entry. Requirement-named tests: `test_train_tune_on_validation`, `test_security_upload_checks_package_checksum`.

## Format: `[ID] [P?] [Story] Description`

---

## Phase 1: Foundations (config and data)

- [x] T001 Write tests in `tests/unit/test_config_check.py` (**add** new test functions only; do not change existing ones) for plan decision 1: `method: frozen_knn` accepted without `training`/`model`; `method: linear_probe` needs `probe` with `epochs`, `lr`, `weight_decay`, `batch_size`, `seed`; unknown `method` refused; `eval_protocol` must be `gallery` or `leave_one_out`; a split given as a path needs `label_rule: sop_product`; `objects` is optional when every split is a file; `splits.test` optional for frozen methods but still required for `fine_tune`. Run them and see them FAIL.
- [x] T002 [P] Write `tests/unit/test_split_files.py`: `read_split_file` on a tmp dataset with SOP-style names (`bicycle_final/111085122871_0.JPG`, `bicycle_final/111085122871_1.JPG`, `chair_final/222_0.JPG`) gives labels `111085122871`, `111085122871`, `222`; a missing picture raises and names the path; a line with `..` or an absolute path raises (`test_split_file_rejects_paths_outside_dataset`); blank lines are skipped; an empty file raises. Run it and see it FAIL.
- [x] T003 [P] Write `tests/unit/test_leave_one_out.py`: on 6 hand-made unit vectors with labels [a, a, b, b, c, d], `recall_at_k_leave_one_out` matches hand-computed Recall@1 and Recall@5, never matches a query with itself, and reports 2 dropped queries (c and d have no partner). Run it and see it FAIL.
- [x] T004 Implement plan decision 1 in `check_config` (`src/zen_glasses/common.py`) and `list_split(cfg, name)`; adapt `load_config` so `objects_by_id` is `{}` when there is no `objects` list.
- [x] T005 Create `src/zen_glasses/data/splits.py` (plan decision 2) and add `recall_at_k_leave_one_out` to `src/zen_glasses/evaluate/metrics.py` (plan decision 8).
- [x] T006 In `src/zen_glasses/train/records.py`: a split given as a file path is fingerprinted by the sha256 of that file (plan decision 3); a missing test split is recorded as absent. Add a test for this in `tests/pipeline/test_repeat_run_records.py` as a **new** function, and see it fail first.

**Checkpoint**: unit tests green; existing tests green.

---

## Phase 2: User Stories 1 and 2 — rungs 1 and 2 (P1)

- [x] T007 [US1] [US2] Write `tests/pipeline/test_frozen_rungs.py` (CPU via `ZEN_DEVICE`, stand-in backbone, `image_size: 32`, tiny random JPEGs in `tmp_path`): (a) rung 1 on session layout writes `scores.json` with `recall_at_1`, `recall_at_5`, `queries`, `dropped`, `protocol: gallery`; (b) rung 1 on a split-file layout uses `leave_one_out`; (c) a second rung 1 run reuses the cache (monkeypatch the embed function to count calls; zero calls the second time) and a changed val split file recomputes; (d) rung 2 on both layouts writes `scores.json`, and two rung 2 runs with one seed match within 0.005; (e) `test_train_tune_on_validation`: with a test split present, wrap `common.load_image` / PIL open so any test-split path raises, and rungs 1 and 2 still finish. Run it and see it FAIL.
- [x] T008 [US1] [US2] Create `src/zen_glasses/train/frozen.py` (plan decisions 4–6) and make `train(cfg, run_dir)` in `runner.py` dispatch on `method` (the `fine_tune` path unchanged). Both frozen methods write the task 101 run record, `scores.json`, and print a short score table. Rung 2 on leave-one-out prints and saves `"caveat": "probe knows training products only; fingerprints are probe scores"`.
- [x] T009 [P] [US1] [US2] Add `configs/rung1.yaml`, `configs/rung2.yaml` (`rung: 1`/`2`, `dinov2_small`, pretrained, `data_dir: datasets/sop`, splits `splits/sop_v1/train.txt` and `val.txt`, `label_rule: sop_product`, `image_size: 224`, probe settings for rung 2 `{epochs: 30, lr: 1.0e-3, weight_decay: 1.0e-4, batch_size: 1024, seed: 0}`), and `configs/fake_rung1.yaml`, `configs/fake_rung2.yaml` (fake session data from `make smoke`, stand-in backbone).

---

## Phase 3: User Story 3 — the model package (P1)

- [x] T010 [US3] Write `tests/unit/test_package.py`: `write_package` then `load_package` round-trips (manifest fields of system.md §3.5 plus `threshold_rule`, an `Embedder` with the right `dim` whose `embed` gives unit rows, `manifest["trained_by"] == "pretrained"`); `test_security_upload_checks_package_checksum`: changing one byte of `model.safetensors` makes `load_package` raise with "checksum" in the message; a manifest whose `weights` names a path outside the folder is refused. Run it and see it FAIL.
- [x] T011 [US3] Create `src/zen_glasses/models/package.py` (`load_package`) and `src/zen_glasses/export/` (`__init__.py`, `package.py` with `write_package` and `export_frozen(cfg)`, `__main__.py` for `python -m zen_glasses.export --config C [--out DIR]`), following plan decision 7. Export refuses a run without `scores.json`.
- [x] T012 [US3] Add `artifacts/` to `.gitignore` and `"artifacts/dinov2-frozen/manifest.json"` (a `.pt` path would already be ignored by `*.pt`, so it would not test the new rule) to `MUST_BE_IGNORED` in `tests/test_repo_hygiene.py`.

---

## Phase 4: Polish

- [x] T013 [P] Add to `docs/README.md`'s "Run the pipeline" section: how to run rungs 1–2 (fake configs now, SOP configs once `splits/sop_v1/` exists) and how to export the frozen package.
- [x] T014 Check `perception/`, `memory/` and `models/` import nothing from `train/`, `data/`, `evaluate/`, `export/` (grep). Run `make format`, `make check`, `make smoke` (wall time), `make security`; then by hand `make smoke` followed by `train --config configs/fake_rung1.yaml`, `train --config configs/fake_rung2.yaml` and `export --config configs/fake_rung1.yaml --out <system temp dir>/pkg`. Report exact results. Do not commit.

## Dependencies

Phase 1 → Phase 2 → Phase 3 → Phase 4. T002 and T003 in parallel; T009 alongside T008.
