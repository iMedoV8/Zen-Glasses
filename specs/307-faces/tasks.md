# Tasks: Faces

**Input**: [spec.md](spec.md), [plan.md](plan.md)

## In short

Build the models, storage, recognition and teaching first. Then add sightings, reminders and "who did I see?", and finish with forget, measurements and documents. In each code step, write the tests, see them fail, then write the code and run them. Source paths are under `src/zen_glasses/`.

`[US1]`–`[US6]` are the spec's scenarios: learn, name, strangers, who did I see, reminders, forget. Do T001–T014 in order. Many steps share files, so none is marked `[P]`. **Do not release anything before T011:** until then, forgetting a person may leave some of their data in memory.

**Rules for every step:** use fake models, drawn pictures, made-up names and temporary folders. Never use a real face, model file, download, cloud service or AWS. Pause work with events, not sleeps. Change existing tests only as [the plan](plan.md#existing-tests-that-must-change) says. If another one fails, stop and report it. Codex does not commit, install anything or open `~/.zen-glasses`.

## Before code

- [ ] T001 **Coordinator:** show the team lead these documents and get the score cutoff. Run `make setup` in this worktree. Run all local checks on this commit, and read 211's GitHub checks. Back up any real memory data before opening it with version 6. No real data is needed for the tests.

## Models and storage

- [x] T002 In new `tests/perception/test_faces.py`, test the model loader with tiny stand-in files and fake OpenCV classes. Then add it to new `perception/faces.py`, and add `face_threshold` to `config.py` and `configs/app.yaml`.
  - Check the pinned SHA-256 values before OpenCV opens either file. Refuse missing or wrong files.
  - Resize, then scale boxes and landmarks back to the original picture. Test pictures that need no resizing, portrait pictures, and odd sizes.
  - Return 128 finite, nonzero numbers. Test no faces, a failed detection, and invalid boxes, landmarks and fingerprints.
  - Refuse cutoffs that are not finite numbers, are 0 or less, or are above 1.
- [x] T003 [US1] Test in `tests/memory/test_database.py` and new `tests/memory/test_people.py`. Then add version 6 to `memory/database.py`, and saving and loading people to `memory/store.py`.
  - Upgrade every older version with linked rows, and keep every row. A failed upgrade changes nothing. Change only the version checks listed in the plan.
  - Save a new person, or add to an existing one: all 10 fingerprints and the date, or nothing. Test used names, wrong types, cancellation, a missing person and a COMMIT error before and after the save. Write no close-ups or other pictures.
  - Reading back skips wrong model keys, lengths and values, without stopping other people from loading.

## Recognise people

- [x] T004 [US2] [US3] Test in `tests/perception/test_tracker.py`, `tests/perception/test_pipeline.py` and `tests/perception/test_faces.py`. Then connect faces to `perception/tracker.py` and `perception/pipeline.py`.
  - Object and face track IDs never clash. Faces work when no items are taught, and video search has no face models.
  - Show a name only after 3 pictures in a row at or above the cutoff. Test just below it, exactly at it, a lost face, a tie, and two faces that match one person.
  - Make fingerprints for at most 5 faces, and for none when nobody is taught or being taught. A sixth face is "unknown".
  - Switching the item model clears item names but not people's names. Resetting tracks clears both.
  - Faces go in the separate `FrameResult.people` list, so live messages, reminders, sightings and video search cannot use them yet. Item results are the same with faces on or off, except that new item tracks can get different ID numbers. Each item must still keep its own number while it is tracked.
  - Unknown faces have no ID or name, and confidence 0 (`test_faces_strangers_unknown`). If finding faces or making one fingerprint fails, items still work.
- [x] T005 [US1] [US2] Test start-up and health in `tests/api/test_recognition.py` and new `tests/api/test_live_people.py`. Then change `api/startup.py`, `api/app.py` and `api/__main__.py`. Add faces in a separate start-up step, and keep `load_recognition()` without arguments.
  - Show both face models as `ready` only when both load; otherwise, both show `not_loaded`. If either fails, faces stay off and items still work. Health replies show no local paths.
  - Restore people after a restart, including when no items are taught. A bad row affects only itself, and the output gives only counts.

## Teach a person

- [x] T006 [US1] Test in new `tests/perception/test_face_teaching.py`. Then add face captures to `perception/faces.py` and `perception/pipeline.py`.
  - Choose the tapped face, or the largest. Refuse old tracks and the wrong type.
  - Skip small or blurry faces. Stop for a lost or overlapping face, a fingerprint that does not match the first, or a timeout. Never switch to another face after a gap.
  - Object teaching still works, and ignores face captures. While teaching, do not make fingerprints for other faces just for teaching.
- [x] T007 [US1] Test in `tests/perception/test_enrolments_service.py`, `tests/api/test_enrolment.py` and `tests/api/test_live_people.py`. Then change `enrolment/items.py` and `api/enrolments.py`.
  - Test a new and an existing person, all 10 steps, a disconnect, a timeout, another teaching request, name races, shutdown and a failed save. Only a complete save changes live recognition (`test_faces_learn_on_naming`).
  - A `kind` gives 422, and missing face models give 503. No close-up, fingerprint or private error appears in any reply, log or message.

## Memory and reminders

- [x] T008 [US2] [US3] Test in `tests/api/test_memory_live.py` and `tests/api/test_live_people.py`. Then change `api/live.py`, `api/live_memory.py` and `memory/store.py`.
  - Names and unknown faces have the right live message format.
  - Save people with the 10-second gap and `sface` as the model. Test a person and item in one picture, and two people. **Each saved picture's list includes everyone else recognised in it.**
  - Only unknown faces: compare the database and files before and after. Nothing is saved (`test_faces_strangers_unknown_saves_nothing`). If a stranger is in an item's picture, no row or fingerprint of their own is added.
  - Video results still accept only items. A busy memory worker never queues live sightings or slows live answers.
- [x] T009 [US4] Test in `tests/memory/test_people.py` and `tests/api/test_live_people.py`. Then add `people_seen_since` to `memory/store.py`, add new `api/people.py`, and connect it in `api/app.py`.
  - Use a fixed clock and time zone. Test just before midnight and exactly at it, and 23- and 25-hour days. Test first and last times, several people, no people, a custom `since`, and forgotten people. Leave out items and video sightings (`test_faces_who_today`).
  - Check pairing, `no-store`, a missing time zone, invalid dates and closed memory.
- [ ] T010 [US5] Test in `tests/reminders/`, `tests/memory/test_reminder_store.py`, `tests/api/test_reminders.py` and `tests/api/test_live_people.py`. Then allow people in `memory/store.py`, and connect them in `api/live.py` if T008 did not.
  - Follow `remind-fire` exactly, as items do: the 1 second counts from the first of the matches in a row, and nothing fires before the name is confirmed on the third. Test a repeat, a failed send, an unknown face, changes to a reminder, and an item and a person together (`test_remind_on_person`). Change only the existing checks listed in the plan.

## Forget

- [ ] T011 [US6] Test in new `tests/api/test_people_forget.py`, and extend `test_forget_delete_all` in `tests/memory/test_forget.py` and `tests/api/test_live_forget.py`. Then change `memory/store.py` and `perception/pipeline.py`. If another file must change, stop and report it first.
  - Forget a person with fingerprints, sightings, reminders, their own pictures, and items' and other people's pictures that list them. Delete their data and those pictures. Keep the other people and items, and their sightings, with a removed-picture marker. Keep unlisted pictures and items' close-ups.
  - The fingerprint counts are right in both the question and the report. No face data remains in the gallery, tracks or latest boxes, or after a restart.
  - Pause before and after the fingerprint, before the commit and before the live update. If forget cancels teaching before the last `may_commit` check, nothing is saved. Otherwise, forget waits and removes what was just saved, from both the database and live recognition. Teaching, old pictures, reminders and audience copies cannot bring the person back.
  - "Forget everything" clears every face. If the database save fails, keep the person, their fingerprints and live recognition.

## Check and finish

- [ ] T012 **Coordinator:** review all the code and tests, especially strangers, forget races, locks and the 5-face limit. Turn off important safety checks one at a time and confirm that their tests fail, then restore them. Run `make check` and `make smoke` on the exact commit, then `make security`.
- [ ] T013 **Coordinator, with real models:** copy the two checked files into this worktree's git-ignored `artifacts/` folder. Check their hashes again, and measure speed as in the plan. **With teammates who agree,** check a taught person, someone who was not taught, two people, side views, dim light, distance and forget. Record the cutoff, counts and laptop, but no names. Save no extra pictures, then forget everyone taught for the test. If a name is wrong, or speed is below 4 pictures a second, stop and ask the team lead. If there are no teammates or final models, say what was not tested.
- [ ] T014 Update the documents listed in the spec. Say that YuNet and SFace are pretrained. Open a draft pull request into `task/211-video-search`. Say who wrote and reviewed it, which existing tests changed and why, that **no teammate reviewed it**, what was not tested, and that version 6 needs a backup. Before merging, ask the team lead about the missing teammate reviews.
