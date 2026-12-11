# Tasks: Find an item after it moves (app fixes)

**Input**: [spec.md](spec.md), [plan.md](plan.md), [quickstart.md](quickstart.md)

> **In short.** Tests come before the code they check, and each is shown failing first. Codex writes T002–T012; Claude reviews every diff and reruns `make check`. Stories 1 and 2 are independent; story 3 uses story 2's choosing code; story 4 uses story 3's command.

Tests are named after requirement tags where one fits (`RULES.md` §5).

## Phase 1: Setup

- [x] T001 Add `configs/moved_item_check.yaml`: role → place folder names (`teach`, `teach_again`, `calibrate`, `find`), `min_taught_pictures: 30`, `min_untaught_pictures: 10`, `max_views: 50`, CORe50 `test_sessions: [3, 7, 10]` and empty CORe50 role sessions. A test in `tests/unit/test_moved_item.py` loads it and checks the fields and that `find` is not a cutoff place.

## Phase 2: Foundational

- [x] T002 Tests, then `MemoryStore.view_count(entity_id)` in `src/zen_glasses/memory/store.py`: the number of distinct close-ups for an item; 0 for an unknown ID. In `tests/memory/test_store.py`.

## Phase 3: User Story 1 — teach again in a new place (P1)

**Goal**: "this is <item>" for a known item asks to add views; "yes" adds 10 views and keeps the old ones; a cap of 50.
**Independent test**: fake models; teach, teach again with "yes", 20 views, first 10 unchanged, a picture near only the new views matches.

- [x] T003 [US1] Tests, then the cap in the store: `save_examples` for an existing item raises `ItemFull` (a `ValueError`) inside its transaction when the views plus the new ones would pass `max_views`, and nothing is written; a second teaching keeps every earlier row and file byte for byte (`test_teach_no_retraining_adds_views_keeps_old`, `test_teach_start_item_full_at_save`). Files: `src/zen_glasses/memory/store.py`, `tests/memory/test_store.py`.
- [x] T004 [US1] Tests, then the cap at start in `src/zen_glasses/enrolment/items.py` (`MAX_VIEWS = 50`): `start(..., add_to_existing=True)` on an item with views + 10 > 50 raises `ItemFull` before any collecting, with the message "<name> already has 50 views, the most it can keep. Forget it and teach it again to start fresh."; the API answers 422 `VALIDATION_ERROR` with that message; after success the gallery holds old and new vectors and a query near only the new ones matches (`test_teach_start_item_full`, `test_teach_no_retraining_new_views_match`). Files: `tests/perception/test_enrolments_service.py`, `tests/api/test_enrolment.py`.
- [x] T005 [US1] Tests, then the add-views question in `src/zen_glasses/assistant/service.py`: for an existing **item**, `_teach` replies "You already taught <name>. Add views from here? Say yes or no." with `confirm=True` and starts nothing; a full item gets the cap message and no question; "yes" within 30 seconds calls `teaching.start(name, "item", add_to_existing=True)` with the stored name; "no", other text or a late reply gives "OK, I kept <name> as it was. Use another name to teach something new." and starts nothing; an item forgotten or renamed meanwhile gives "<name> is already gone."; a person's name still gives "That name is already in use."; a newer question replaces an older one; cancel phrases still win (`test_teach_start_add_views_question`, `..._yes`, `..._no`, `..._timeout`, `..._item_changed`, `..._person_name`). File: `tests/assistant/test_service.py`.
- [x] T006 [US1] Test that forgetting an item taught twice removes every row and file from both teachings (`test_forget_delete_all_views_from_every_teaching`) in `tests/api/test_live_forget.py`. Code changes only if it fails.

**Checkpoint**: story 1 works on its own.

## Phase 4: User Story 2 — the camera cutoff (P1)

**Goal**: one command chooses the cutoff from labelled close-ups with `pick_threshold` and can write it into the package.
**Independent test**: a fake package and generated pictures give the cutoff `pick_threshold` gives on the same scores.

- [x] T007 [P] [US2] Tests, then the folder reader in `src/zen_glasses/evaluate/camera_cutoff.py`: `<root>/<place>/<label>/<file>` for JPEG and PNG only, read with the close-up checks (size limit, real picture); unknown labels (not a `teach` label or `untaught`) stop with the folder named; a folder hash from sorted relative paths and file bytes (`test_camera_cutoff_reads_labelled_folder`, `..._rejects_unknown_label`, `..._bad_picture`). File: `tests/unit/test_camera_cutoff.py`.
- [x] T008 [US2] Tests, then scoring and choosing: per model, a gallery from `teach`, each `calibrate` picture's best item and score (ties → not named, as `Gallery.best_match`), `correct = guess == label` (`untaught` never correct), then `pick_threshold`; refuses below the minimum counts or when no cutoff reaches 0.95, changing nothing; never opens `find` (`test_train_threshold_camera_matches_pick_threshold`, `..._too_few_pictures`, `..._no_cutoff`, `test_camera_cutoff_never_reads_find`). File: `tests/unit/test_camera_cutoff.py`.
- [x] T009 [US2] Tests, then the command `python -m zen_glasses.evaluate.camera_cutoff --config --package --pictures [--write | --reset]`: always saves `results/camera_cutoff_<package>_<date>.json` (cutoff, counts, table, folder hash, weights hash, commit); `--write` writes `threshold`, `package_threshold` (only when absent), `threshold_rule: camera_max_f1_precision_0.95` and `threshold_source` through a temporary file and rename; `--reset` sets `threshold` back to `package_threshold`; `load_package` still accepts the package and `ObjectMatcher.load` uses the new cutoff (`test_train_threshold_write_keeps_package_threshold`, `..._reset`, `..._second_write_keeps_original`). File: `tests/unit/test_camera_cutoff.py`.

**Checkpoint**: story 2 works on its own.

## Phase 5: User Story 3 — the live moved-item check (P2)

**Goal**: record labelled close-ups; score the four rows per model from files.
**Independent test**: hand-worked scores give the expected counts in each row.

- [x] T010 [US3] Tests, then `src/zen_glasses/evaluate/moved_item_live.py`: for each package, rows `before` (gallery `teach`, package cutoff), `views_only` (`teach` + `teach_again`, package cutoff), `cutoff_only` (`teach`, camera cutoff from T008), `after` (both); each row: Recall@1 among taught `find` pictures, named right, named wrong, not named, untaught named, with `wilson_interval`; labels "trained by us" or "pretrained" from `trained_by`; the CSV `results/moved_item_live_<date>.csv` with commit, config and hashes; the same input gives the same file (`test_moved_item_four_rows_hand_worked`, `test_moved_item_repeatable`). File: `tests/unit/test_moved_item.py`.
- [x] T011 [US3] `scripts/moved_item_record.py`: a guided laptop-camera recording (OpenCV window, keys like `scripts/item_live_check.py`) using the app's `Detector`, `_crop` and `make_closeup`, saving only close-up JPEGs to `datasets/moved_item_live/<date>/<place>/<label>/NNN.jpg`; refuses a folder outside `datasets/`. A test of its save-path helper only (`test_moved_item_record_paths_stay_in_datasets`) in `tests/unit/test_moved_item.py`. Run by hand.

## Phase 6: User Story 4 — the CORe50 hook (P3)

- [x] T012 [US4] Tests, then a CORe50 reader in `src/zen_glasses/evaluate/moved_item_live.py` and `--core50 --teach --teach-again --calibrate --find --untaught` on the command: `s<N>/o<M>/*.png` → places and labels; untaught objects left out of every gallery; sessions 3, 7 or 10 in any role stop with "these are CORe50 test sessions"; a missing folder says where it was expected and that the download needs approval (`test_core50_layout`, `test_core50_refuses_test_sessions`, `test_core50_missing_folder`). A tiny generated folder; no download.

## Phase 7: Polish

- [x] T013 Documents: `docs/requirements.md` (`teach-start`, `train-threshold`, wording approved by the team lead), `docs/system.md` (teaching: the views cap and the add-views question), `docs/README.md` (how to set the camera cutoff, link to quickstart).
- [ ] T014 (part done: gallery timing measured; the live recording waits for the team lead) Measure: time `Gallery.best_match` with 10 and 50 views for 10 items; the team lead records the live check (quickstart steps 1–3) with rung 5 triplet and the frozen DINOv3; write `docs/quick-tests/moved-item-live-check.md` with the four rows, both cutoffs and what is not tested.
- [x] T015 Gate: `make check`, `make smoke`, then commit, then `make security` (its own exit code). Nothing pushed.

## Dependencies

- T001 → T007–T012. T002 → T003 → T004 → T005. T006 after T003.
- Story 2 (T007–T009) does not need story 1. T010 needs T008. T012 needs T010. T014 needs T009–T011 and the team lead's recording.

## Parallel work

- T003–T005 (store, teaching, voice) and T007–T009 (cutoff) touch different files and can be briefed to Codex as two separate jobs, reviewed one after the other.

## Implementation strategy

MVP = story 1 plus story 2: the two app fixes. Then story 3 for the numbers, then story 4 as the hook.

## Notes from building

- T001: `max_views` was left out of the config; the app's only cap is `MAX_VIEWS` in the store.
- T005: the question is asked only for an item with a detector kind, so `tests/api/test_assistant_chat.py` stays unchanged.
- T009: `--reset` reads only the manifest and needs no pictures.
- Known and accepted: when choosing a cutoff, an exact tie between two items counts as a wrong name (the app says nothing for a tie). It is rare and only makes the cutoff slightly stricter.
