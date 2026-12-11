# Implementation Plan: Find an item after it moves (app fixes)

**Branch**: `task/315-moved-item-app-fixes` | **Date**: 2026-12-06 | **Spec**: [spec.md](spec.md)

## In short

Two small app changes and one measuring tool. (1) The voice assistant asks "add views?" when a known item is named again; "yes" uses the existing `add_to_existing` teaching path, now with a 50-view cap. (2) A command picks the live cutoff from labelled camera close-ups with the existing `pick_threshold` code and writes it into the package, keeping `package_threshold`. (3) A camera script records labelled close-ups exactly as teaching cuts them, and a scoring command turns them into the before/after table. The same command reads CORe50's folder later. We know it works when the tests pass on fake models and the live check gives its table.

```text
"this is my keys" ─► item exists? ─► views + 10 ≤ 50? ─► ask "Add views from here?"
                                         │ no: "already has 50 views…"      │ yes (30 s)
                                         ▼                                   ▼
                                       stop                 teaching.start(add_to_existing=True)
                                                            → 10 new close-ups added, old kept

datasets/moved_item_live/<date>/
  teach/<label>/*.jpg        desk, 10 close-ups per item   ─┐ gallery "before"
  teach_again/<label>/*.jpg  2nd place, 10 per item        ─┘ + these = gallery "after"
  calibrate/<label|untaught>/*.jpg  2nd place  ─► camera cutoff (gallery = teach only)
  find/<label|untaught>/*.jpg       other room ─► the four rows, scored once per model
```

## Decisions

- **Reuse, do not rebuild.** Adding views already exists behind `add_to_existing` (task 304, scenario 4). This task adds the voice question, the cap and tests that old views stay. The cutoff uses `evaluate/threshold.py::pick_threshold` unchanged and the same 0.05 table as the package export.
- **The question uses the forget question's pattern.** The assistant keeps one waiting question with a 30-second deadline and `rules.yes_or_no`. It gains a second kind of waiting question; the newest question replaces the older one, as today.
- **Cap = 50 views, refused when full** (approved by the team lead, 2026-12-06). Each teaching saves exactly 10, so 5 teachings. Refusing keeps "never replace" true and is the simplest rule. The count is the number of distinct close-up files for the item. The store checks it again inside the save transaction, raising `ItemFull` (a `ValueError`), which the API already turns into `VALIDATION_ERROR` (422) with the message. No new error code.
- **One camera cutoff per package, chosen in the "moved" situation:** gallery from the `teach` place, scored pictures from the `calibrate` place. This is what the app faces after an item moves. The `find` place is never read by the cutoff command, and the scoring command never chooses a cutoff.
- **Scoring is per picture**, not "3 in a row". It shows how often one picture would be named right or wrong; the live app's 3-in-a-row rule only makes wrong names rarer. The note says so.
- **The cutoff lives in the package's `manifest.json`.** The app already reads `threshold` from there, so the app needs no change. `package_threshold` is written once and never overwritten. `threshold_rule` becomes `camera_max_f1_precision_0.95`, and `threshold_source` records the folder hash, counts, date and commit. The file is written to a temporary file and then renamed, so a crash leaves the old one. The test copy's hand-set 0.60 is not touched by this task.
- **Saved close-ups, not live-only numbers.** Saved close-ups make the numbers repeatable and let rungs 6 to 8 be measured on the same check. They are objects only, in git-ignored `datasets/`.
- **CORe50 hook = a second folder reader**, mapping `core50_128x128/s<N>/o<M>/*.png` to places and labels, with the roles named by the caller. Sessions 3, 7 and 10 are refused. Pictures are 128 px; the model's own transform resizes them, as for any close-up.
- **One small config,** `configs/moved_item_check.yaml`: the role → place names, the minimum counts (30 taught, 10 untaught), and the CORe50 role sessions left empty until the ladder's split file exists. Results files record the config, commit, package weight hashes and the folder hash.

## Technical Context

**Language/Version**: Python 3.12, `uv` · **Primary Dependencies**: existing only (NumPy, OpenCV, PyTorch via the model packages, PyYAML, Pillow). No new package.
**Storage**: the existing SQLite `example` table; package `manifest.json`; close-ups under `datasets/moved_item_live/`; small CSV and JSON files in `results/`.
**Testing**: pytest, fake embedders and generated pictures (no people, no real weights, no network).
**Target Platform**: the demo laptop (M5 MacBook Air), laptop camera for the recording.
**Performance Goals**: live view stays ≥ 4 pictures a second; gallery search with 50 views per item measured.
**Scale/Scope**: a few items; up to 50 views each; a few hundred labelled close-ups per live check.

## Constitution Check

- I (documents): the spec links tags, and proposes two wording changes in `docs/requirements.md` (`teach-start`, `train-threshold`) for the team lead. Decision 23 (the moved-item decisions) is not merged yet; flagged in the spec.
- II (tests first): every task starts with a failing test. No test is deleted or weakened. `tests/api/test_assistant_chat.py` expects "already in use" for an existing item with no detector kind. That test stays unchanged: the question is asked only for an item with a kind, because an item without one cannot take views (found by Codex while building T005). The API's `NAME_TAKEN` tests stay unchanged too.
- III (honest experiments): the cutoff never sees the find room; CORe50 test sessions are refused; numbers come from saved files and a config; pretrained vs trained labelled in every row.
- IV (privacy): see the table below. V (ladder first): no training time used. VI (simple): no new table, error code, dependency or page.

## Privacy and security: rules touched

| Rule (RULES.md section 2) | How this change touches it | Response in this design | Test that covers it |
|---|---|---|---|
| Forget means forget | An item can now have close-ups from several teachings | Forget already deletes every close-up row and file of the entity | `test_forget_removes_views_from_every_teaching` |
| Store little; Decision 20 | More close-ups per item | Cap of 50; kept until forgotten, as Decision 20 says | `test_teach_start_item_full` |
| Commands are data | "yes" starts a teaching | Only a waiting add-views question with a matching, unchanged item; the name comes from the store, not the reply | `test_teach_start_add_views_yes`, `..._item_changed` |
| Nothing personal in git | Recorded close-ups | Saved only under `datasets/` (git-ignored); the hygiene test already covers `datasets/` | existing `tests/test_repo_hygiene.py` |
| Strangers stay unknown | Close-ups from a camera script | Item boxes only, no face code runs; the recorder deletes any close-up with a person in it (written in the quickstart) | by hand |
| Downloads | CORe50 | The hook downloads nothing; the dataset needs its own yes | `test_core50_missing_folder` |
| Hostile pictures or manifest | Command reads files | Pictures are read with the close-up reader (size limits, real image check); labels must be known; the manifest's weights are still checked by `load_package` | `test_camera_cutoff_rejects_unknown_label`, `..._bad_picture` |

**Second review needed**: **yes** — this changes teaching (enrolment). Both teammates review before main (`RULES.md` §2). Nothing is pushed or merged in this task.

## Experiment integrity

| Question | Answer |
|---|---|
| Ladder rung(s) this task adds or changes | None. It measures installed packages (rung 5 triplet, and the pretrained frozen DINOv3 for comparison). |
| Datasets and splits used | Live: our own close-ups split by place (teach, teach_again, calibrate, find). CORe50 later: split by session, roles named by the caller. |
| Can any test picture leak into tuning? | The cutoff command reads only `teach` and `calibrate`; the scoring command reads `find` and never chooses. CORe50 sessions 3, 7, 10 refused. Tests: `test_camera_cutoff_never_reads_find`, `test_core50_refuses_test_sessions`. |
| Seeds and config | No randomness. `configs/moved_item_check.yaml`; results record commit, config, package hashes and folder hash. |
| Metrics reported | Recall@1 among taught items; named right / wrong / not named; untaught named; Wilson 95% intervals. |
| Baseline to beat | None promised. "Before" is measured first, on the same pictures. |

## Performance: targets touched

| Target | Why this change can affect it | Measurement | Baseline | Budget |
|---|---|---|---|---|
| Live view ≥ 4 pictures a second | Gallery search compares with every view | Time `Gallery.best_match` with 10 vs 50 views for 10 items (a short timing in the live check note) | 2 Dec: item model 19 ms a call, whole picture 65 ms | Search stays under 1 ms |
| Teaching ~10 pictures, no retraining | Unchanged | — | — | — |

## Test levels used

- Unit: the cap count, the cutoff choice on hand-worked scores, the four rows on hand-worked scores, the folder readers, the manifest write and reset.
- Service: the voice question, yes/no/timeout, item changed or forgotten meanwhile, the cap at start and at save.
- Store: views from two teachings, the cap inside the transaction, forget removes all.
- None for the camera script beyond a test of its save-path helper (it needs a camera); it is run by hand.

## Who does what

| Part | Done by | Brief or review |
|---|---|---|
| Spec, plan, tasks, tests' list, review of every diff, `make check`, commits | Claude (orchestrator) | — |
| T001–T012 code and tests | Codex (gpt-6.2-sol, high) via `codex-delegate` | Claude reviews each diff and reruns the gate |
| Recording the live check (camera, objects) | Team lead | `quickstart.md` |
| Second review before main | Both teammates | Pull request, later |

## Project Structure

```text
specs/315-moved-item-app-fixes/   spec.md · plan.md · quickstart.md · tasks.md
src/zen_glasses/
├── memory/store.py               view_count(); cap check in save_examples (ItemFull)
├── enrolment/items.py            MAX_VIEWS = 50; check before collecting
├── assistant/service.py          the add-views question and its yes/no
├── evaluate/camera_cutoff.py     NEW: folder reader, scoring, choose, write/reset manifest; CLI
└── evaluate/moved_item_live.py        NEW: four-row table, live and CORe50 folder readers; CLI
scripts/moved_item_record.py      NEW: guided camera recording of labelled close-ups
configs/moved_item_check.yaml     NEW
tests/memory/test_store.py · tests/perception/test_enrolments_service.py · tests/assistant/test_service.py · tests/unit/test_camera_cutoff.py · tests/unit/test_moved_item.py
docs/requirements.md (two tags, after approval) · docs/system.md (teaching: views cap) · docs/README.md (how to set the cutoff) · docs/quick-tests/moved-item-live-check.md (results)
```

**Structure Decision**: the existing package layout. `data-model.md` and `contracts/` are not written: there is no new table, and the two commands are described in `quickstart.md` (constitution VI).

## Complexity Tracking

None.
