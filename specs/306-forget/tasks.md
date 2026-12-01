# Tasks: Forget

**Input**: [spec.md](spec.md), [plan.md](plan.md)

## In short

Build the store, live memory, then requests. In each code step, write tests, see them fail, then write code and run them. Use fake models, made-up names, drawn pictures and temporary folders. Pause work with events, not sleeps. Never weaken tests. Codex does not commit, install, use AWS or open `~/.zen-glasses`. Source paths are under `src/zen_glasses/`.

`[US1]`–`[US4]` are the spec's scenarios: forget, ask first, file error, everything. Do T001–T014 in order; steps share files, so none is `[P]`. T012 is the first complete version: do not release earlier parts alone, because older work could bring X back.

## Before code

- [ ] T001 **Coordinator:** confirm the team lead has seen `specs/306-forget/` (`AGENTS.md:71`). Before code changes, measure speed as in `specs/306-forget/plan.md`, without downloading or copying models. Otherwise, record "not measured yet". The starting speed can be measured later from commit `5436404`, so it does not hold up the code.

## Store and files

- [x] T002 Test in `tests/memory/test_database.py`, then change `memory/database.py` and `memory/store.py`: add version 4. Change only the plan's six version checks. Upgrade versions 1–3 with linked rows; keep every row. A failed upgrade changes nothing. Never reuse IDs after deleting the newest or everything, restarting, or directly inserting a higher ID. Test `add_entity` and `save_examples`.
- [x] T003 [US1] Test in new `tests/memory/test_forget.py`, then add `forget_preview` and `forget` to `memory/store.py`.
  - **Item:** collect only its snapshots and close-ups.
  - **Fake person:** collect their snapshot and two item snapshots listing them. Keep those item sightings with markers, plus other pictures and fingerprints.
  - **Everything:** clear all memory except `entity_counter`.
  - Test counts, empty sessions, missing IDs and a second person on a marked sighting. Never delete a marker as a file. Test a failed save and a COMMIT error both before and after saving.
- [x] T004 [US3] Test in `tests/memory/test_forget.py`, then add clean-up and file counts to `memory/snapshots.py` and `memory/store.py`.
  - Test deleted, missing and blocked files, links and folders; never follow links.
  - **Retry:** block one file. X stays gone, the report counts it, the API cannot open it, and the next start deletes it. Also restart after the database save but before file deletion.
  - Remove generated `.tmp` files and missing entities' empty folders. Keep linked, non-empty and current entities' folders. Forget does not delete old rows. Release the store lock before deleting files.

## Live memory

- [x] T005 [US1] Test in `tests/perception/test_gallery.py`, `tests/perception/test_tracker.py` and `tests/perception/test_pipeline.py`, then add `forget` to `perception/tracker.py` and `perception/pipeline.py`. Remove X from both galleries, items, tracks and latest boxes, including after a model switch. Keep other names and start times. `None` clears all.
- [x] T006 [US1] Test in `tests/perception/test_detect.py` and `tests/perception/test_pipeline.py`, then change `perception/detect.py` and `perception/pipeline.py`: add `refresh_prompts`. Keep words other items or active teaching use. With none, the model gets `"object"` but detects nothing; a real `"object"` item still works. Failures log only their type and retry on the next picture.
- [x] T007 [US1] Test in `tests/reminders/test_engine.py` and new `tests/api/test_live_forget.py`, then change `reminders/engine.py` and `api/live_reminders.py`. Clear X's reminders, last-seen time, unsaved deliveries and queued copies; keep others. Pause a create and an edit after saving but before the engine update. Neither they nor a late delivery can restore X.
- [x] T008 [US1] Test in `tests/perception/test_enrolments_service.py`, then add `forget` to `enrolment/items.py`. Stop X's teaching and clear old results with its ID. Keep other teaching. `None` stops all teaching, including starting or saving. Earlier add-to-X requests cannot save later.
- [x] T009 [US1] Test in `tests/api/test_live_forget.py`, then change `api/live_memory.py` and add `api/live_forget.py`: run the plan's jobs in order. Also test with no pipeline or teaching.
  - Hold `_change_lock` through job 1 and event-loop clean-up, but not file deletion. Run forget requests one at a time.
  - **Teaching race:** pause before and after its database save. X must not return to storage, galleries or results. Repeat for everything with a new item.
  - **Headset:** remove its session, save another item in a new one, then disconnect. Only the new row gets an end time.
  - After a failed save, X still works, but stopped teaching stays stopped. Forget finishes if the client disconnects. Shutdown waits for it; later requests return 503.
- [x] T010 [US1] Test in `tests/api/test_live_forget.py`, then change `api/live.py`: block older pictures.
  - **Picture race:** pause during recognition and while waiting for `send_lock`. The headset gets one empty answer. There is no reminder, audience picture or snapshot, even for another item. The next picture works.
  - **Save race:** a sighting save submitted earlier finishes before job 1; forget includes it. No new sighting save starts while `busy`.
  - A slow audience page gets no later messages from an old batch. Another item's teaching still gets its example. After a failed forget, pictures work. While file deletion is paused, pictures still get answers.

## Requests and full test

- [x] T011 [US2] Test in `tests/api/test_live_forget.py` and `tests/api/test_memory.py`, then add `api/forget.py` and change `api/app.py` and `api/memory.py`. Add the plan's fake methods in `tests/api/conftest.py`.
  - Test pairing, missing memory, invalid/unknown IDs and repeats. Missing, `false`, `1`, `TRUE` and `confirmed=true` change nothing. Check the 409's name, type, counts and person notice.
  - Check both 200 statuses, actual counts and the person notice. Reports and logs contain no names, reminder text or file names. Removed pictures show `snapshot_url: null` and return 404.
- [x] T012 [US1] [US4] Finish `test_forget_delete_all` in `tests/api/test_live_forget.py` with the real store and API, plus fake models. Fix any failures.
  - For an item, a fake person and everything, find all data first. Then check the database, all file subfolders, memory, live results, a model switch and a restart. Only `entity_counter` may stay after forgetting everything.
  - All three person copies go; allowed pictures stay. Snapshots go at the first start after 7 days, and close-ups with their item. Other items still work. After forgetting everything, pairing, settings and models stay, and teaching works.

## Documents and checks

- [x] T013 Update only lines listed in `specs/306-forget/spec.md`, with short additions beside them; show the coordinator the wording before merging.
  - Use the exact approved wording for people and the spec's item choice. In `docs/design.md`, record that **the team lead chose B** and **the coordinator made the other choices**. Close Decision 19's 306 question; keep its 308 question open.
  - In `docs/system.md`, add request formats, null pictures, version 4 and file retries. In `docs/requirements.md:99`, describe one database transaction, then file deletion with retries.
  - Replace `docs/training-and-data.md:212` with: "I can ask for my data to be deleted at any time. The team deletes its recordings of me within 24 hours. In the app, 'forget' deletes what it saved about me and pictures where it recognised me. I may remain in pictures where it did not: snapshots until the first brain start after 7 days, and teaching close-ups until their item is forgotten;" Keep the other promises. This wording is proposed, not approved.
- [ ] T014 Run `make check`, `make smoke` and `make security`; read the results. The coordinator repeats T001's speed check after the code and during forget, then gets a review by a different AI model. Before merging, they ask the team lead about the missing teammate reviews. The pull request says no teammate reviewed it. An AI review is not a teammate review. Do not merge during the training freeze.
