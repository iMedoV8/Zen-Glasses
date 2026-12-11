# Implementation Plan: Faces

**Branch**: `task/307-faces` | **Date**: 2026-12-02 | **Spec**: [spec.md](spec.md)

## In short

Faces run inside today's live picture pipeline, with their own tracker and gallery. A new table holds people's fingerprints. Sightings, reminders, teaching and forget use the existing code, extended to people. Paths are under `src/zen_glasses/` unless they start with `tests/`, `docs/` or `configs/`.

## Technical Context and Constitution Check

- Python 3.12, with OpenCV 5.1.0 already installed. **No new packages, downloads, cloud use or training changes.**
- This branch starts at 211's `e276a5c`, which includes 306. Its pull request targets `task/211-video-search` until that merges. It cannot merge until the team lead ends the rung 5 freeze.
- Tests come first, and each one is seen failing.

## Design

### Models: new `perception/faces.py`

| File under `artifacts/` (not in git) | Size | SHA-256 | Licence |
|---|---|---|---|
| `yunet/face_detection_yunet_2026may.onnx` | 229,738 bytes | `ebafce4e3c118d6554634be5c27ab333b4c047a9a8c3faf1d7cf93101c22f0f0` | MIT |
| `sface/face_recognition_sface_2021dec.onnx` | 38,696,353 bytes | `0ba9fbfa01b5270c96627c4ef784da859931e02f04419c829e83484087c34e79` | Apache 2.0 |

Source: the official [OpenCV Zoo at `48b10fa`](https://github.com/opencv/opencv_zoo/tree/48b10fa505aeb51fbd127fc60a5c660040e823b7/models). The coordinator copies the checked files from outside git. The loader checks the hashes again and never downloads.

`FaceModels` has two jobs. `find(picture)` returns boxes, landmarks and YuNet scores, and `fingerprint(picture, face)` returns 128 numbers. For finding, shrink larger pictures so the longest side is at most 640 pixels, then scale the results back. Align faces and make fingerprints from the original picture. Start with OpenCV's default YuNet settings. **None of these settings have been measured here.**

`perception/fingerprints.py` checks saved fingerprints and turns them into bytes. It needs only NumPy, because `memory/store.py` uses it too. **Importing `memory/store.py` must not load PyTorch or OpenCV**, and a test checks this. `teaching.py` now imports `read_fingerprint` from this file, with no change in behaviour.

Only the live picture thread uses these models, under the pipeline lock. The pinned SFace SHA-256 is its model key. If either model fails to load, keep faces off and print the reason only in the laptop's terminal. `/api/health` shows both models as `ready` only when both load. Otherwise, both show `not_loaded`.

### Finding, tracking and naming: `perception/pipeline.py`, `perception/tracker.py`

- Faces are an optional part of `PerceptionPipeline`. Video search does not pass them in.
- Keep one `Tracker` for objects and one for faces. They share **one track ID counter**, because a tap sends only `track_id`. This means a new item can get a different number when faces are on. The numbers are only temporary labels, and each track keeps its own. Keep the latest object and face boxes in separate dictionaries. Today's `Tracker()` with no arguments must still work.
- Run faces even when there are no item words. Today `_recognize` returns early in that case. Keep `ModelNotReady` when the item detector or model is missing.
- Check that each face box is finite and cut it to the picture. Skip faces with no visible area or invalid landmarks.
- Put faces in order of size, largest first. If anyone is taught, compare only the first 5 with a separate `Gallery(128)`. Reuse its tie rule and each person's one-face limit, then the tracker's 3-picture rule.
- Put faces in a **separate list**, `FrameResult.people`, which is empty by default. `FrameResult.items` and `ItemDetection` do not change. Live messages, reminders, sightings and video search read only `items`, so faces cannot reach them before their own step (T008 and T010). A face is `confirmed` with a name, or `unknown` with no ID or name and confidence 0.
- If finding faces fails, that picture has no faces. If one fingerprint fails, only that face is unknown. Items always keep working.
- `set_object_model` clears only object names. `reset_tracks` and `forget` handle both trackers.

### Teaching: `perception/faces.py`, `enrolment/items.py`, `api/enrolments.py`

A person uses the same single teaching slot, time limit, progress, disconnect rules and worker as an item. Keep `ItemEnrolments`; do not build a second service. Object code must ignore a face capture, and face code must ignore an object capture.

1. Choose the tapped face, or the largest face in the first picture that has one. Reject a tapped object, an old track or an overlapping face.
2. Follow only that face's box and track, with the same lost-face rule as items. **Never move to another face after a gap.**
3. Skip faces under 64 pixels on their shorter side and blurry ones (the existing sharpness check). These limits have not been measured for faces.
4. Compare each new fingerprint with the first. If its score is below the cutoff, stop and save nothing.
5. After 10 fingerprints, prepare the new gallery on the memory worker, save the person, and update live recognition only after the database commit. Check `cancelled` just before the commit.

Split item and person results clearly, so a face picture can never reach `save_examples` or the close-ups folder. Show "Keep the face in view.", and say "person" rather than "item" in the other messages. A request for a person without working face models returns 503, and one with a `kind` returns 422.

### Database version 6: `memory/database.py`, `memory/store.py`

```sql
CREATE TABLE face_example (
    id INTEGER PRIMARY KEY,
    entity_id INTEGER NOT NULL REFERENCES entity (id) ON DELETE CASCADE,
    model_key TEXT NOT NULL CHECK (length(model_key) > 0),
    fingerprint BLOB NOT NULL CHECK (length(fingerprint) = 512),
    created_at TEXT NOT NULL
)
```

Also add an index on `entity_id`. Do not rebuild any table. The first `created_at` is the date the person was learned. 512 bytes is 128 little-endian 4-byte numbers. Check that each fingerprint is finite and nonzero both before saving and after reading. **Older code cannot open version 6, so back up the memory data first.**

- `save_person` saves the new person (or checks the existing one) and all 10 fingerprints in one transaction, following `save_examples`'s rules for IDs, races and COMMIT errors. It writes no files.
- At start-up, load only current-model fingerprints with the right length and values. Skip the rest and print only counts. One bad row must not stop items or other people from loading.
- `_can_save` allows people too. **`save_video_results` and `_insert_video_results` stay item-only.**
- `people_seen_since(since)` reads people's live sightings (`video_offset IS NULL`) in one query, with their first and last times. It puts the most recently seen person first, then orders by ID.
- `create_reminder` allows people as well as items.

### Live results: `api/live.py`, `api/live_memory.py`, `api/startup.py`, `api/app.py`

- Add `people` to the live message as `type: "person"`, with their state. Reminders get confirmed people as well as items.
- `save_after_send` saves confirmed items and people. Pass one shared list of them all as `others` with every sighting. Use the item model's name for items and `sface` for people. Keep the rule that live saves are never queued behind each other.
- `load_recognition()` still takes no arguments, because an existing test replaces it with a function that takes none. A separate start-up step adds faces with the configured cutoff, only when there is a pipeline. Add `face_threshold` to `configs/app.yaml` and `config.py` as a number above 0 and at most 1. The same cutoff is used to name people and to check that teaching stays on one face.
- New `api/people.py` adds `GET /api/people/seen`. It needs pairing and returns `Cache-Control: no-store`. `since` must include a time zone (422 if not). It returns 503 if memory is closed:

```json
{
  "since": "2026-12-01T22:00:00.000000Z",
  "people": [
    {"entity_id": 4, "name": "Sara",
     "first_seen": "2026-12-02T08:10:00.000000Z",
     "last_seen": "2026-12-02T09:42:00.000000Z"}
  ]
}
```

Work out midnight from the local date, not by subtracting 24 hours. Daylight saving changes can make a day 23 or 25 hours long.

### Forget

306 already deletes the person's row, their own pictures, pictures that list them as nearby, and their reminders. 307 adds:

1. `face_example` rows, deleted with the person, in the forget counts.
2. The person's gallery entries, face track names and the latest face boxes, cleared inside `PerceptionPipeline.forget`. "Forget everything" clears every face.
3. Older face results and person teaching, covered by 306's version check and by cancelling teaching. Tests pause work before and after the fingerprint, before the commit and before the live update.

The save's last `may_commit` check decides which goes first, as it does for items. If teaching is cancelled before that check, it must not save. If the check has passed, the save and live update can finish even if forget starts before SQLite commits. Forget runs next, and removes the saved rows and the live data before it reports that it has finished. Both run in order on the memory worker. Never hold the pipeline and store locks at the same time.

## Existing tests that must change

These checks say that people are not supported yet, or expect the old database version. Change **only** them, keep every other check in each test, and list the changes in the pull request:

| Test | Change |
|---|---|
| `tests/api/test_enrolment.py:84` | Without face models, teaching a person gives 503 `MODEL_NOT_READY` instead of 422 |
| `tests/api/test_reminders.py:86`, the `person.id` case | A person reminder gives 201 instead of 422. Keep the 404 and large-ID cases. If the test's name becomes wrong, change only its name |
| `tests/memory/test_reminder_store.py:67-68` | A person reminder is saved. Still check that a missing entity returns `None` |
| `tests/memory/test_database.py` (7 checks), `tests/memory/test_video_store.py:43` | Expect version 6 instead of 5. Line 64 of `test_video_store.py` stays at 4 |
| `tests/api/test_live_forget.py:1002,1068` | Check the version 6 tables, including that `face_example` is empty after forgetting everything and after a restart. Remove none of its other checks |

If any other existing test fails, **stop and report it**. Do not change it.

## Rules touched

**Privacy (`RULES.md` section 2):** strangers stay unknown, forget, store little, nothing personal in git, downloads and licences, second review, commands are data. Only fingerprints of people the wearer names are saved, in the local database. Tests check the database, files, API replies, logs and live messages. Nothing is sent to the cloud.

**Experiments (section 3):** none. This task does not change training, splits or results, and it reads no project dataset. A check with a few teammates is **not** an accuracy result. The report must not present it as one.

**Speed (section 4):** 4 pictures a second, and reminders within 1.5 seconds. Compare the same commit with faces off and on, with the same pictures and laptop on mains power and nothing else running. Report the median and 95th percentile time for each picture, for no faces, 1 face and 5 faces.

- **Drawn pictures:** time YuNet and SFace separately. YuNet may find no faces in drawings, so make 1 and 5 fingerprints from made-up landmarks. Do not call this face accuracy.
- **Live check:** measure the whole pipeline, including real detection, with teammates who agree. Save no extra pictures. If there are not 5 people, say that 5 faces were not measured live.

## Risks

| Risk | What the plan does |
|---|---|
| A wrong name | Needs the cutoff, 3 pictures in a row and no tie. Test live before the demo, with taught and untaught teammates |
| Teaching mixes two people | Follow one face, stop if it is lost or overlaps another, and compare every fingerprint with the first |
| A crowd slows live view | At most 5 fingerprints a picture for recognition, plus 1 while teaching if the chosen face is not already one of them. Measure 0, 1 and 5 faces |
| Forget misses a picture | Every live sighting lists everyone recognised in it, including people. Tests check items' pictures too |
| A picture has someone the app did not recognise | 306's approved wording already says it may remain |
| A harmful model file | Use only the two pinned files. Check their SHA-256 values before OpenCV opens them |

## Files

- **New code:** `perception/faces.py`, `perception/fingerprints.py`, `api/people.py`.
- **Changed code:** `perception/{pipeline,tracker}.py`, `enrolment/items.py`, `memory/{database,store}.py`, `api/{app,enrolments,live,live_memory,startup}.py`, `config.py`, and `configs/app.yaml`. `api/__main__.py` calls the separate face step. In `perception/teaching.py`, change only where `read_fingerprint` is imported from. If anything else in `perception/teaching.py`, `api/{live_forget,forget,live_reminders}.py` or another file must change, stop and report it before editing it.
- **New tests:** `tests/perception/test_faces.py`, `tests/perception/test_face_teaching.py`, `tests/memory/test_people.py`, `tests/api/test_live_people.py`, `tests/api/test_people_forget.py`. New cases may be added to existing test files. Existing cases change only as listed above.
- **Documents:** the spec's list, plus these three files.
