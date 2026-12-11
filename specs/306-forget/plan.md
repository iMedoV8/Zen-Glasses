# Implementation Plan: Forget

**Branch**: `task/306-forget` | **Date**: 2026-12-01 | **Spec**: [spec.md](spec.md)

## In short

```text
confirmed request → take the reminder lock → in one event-loop step: set busy, stop teaching, submit job 1
  job 1 (memory worker): database transaction → clear old session number → pipeline.forget()
  event loop: version + 1 → clear reminders, teaching results, audience pictures → busy off → release lock
  job 2 (memory worker): delete files → refresh detector words (separate thread) → report
```

Paths are under `src/zen_glasses/`. We use Python, FastAPI, SQLite and pytest, with no new packages. Codex writes the code. Do not build 307.

## Decisions

- **Version 4:** add one-row `entity_counter(last_id)`, starting at the highest entity ID. `MemoryStore._insert_entity` uses `max(last_id, MAX(id)) + 1` in the same transaction. Forget never clears it. Extend `COLUMNS_BY_VERSION`; keep migrations 1–3. Later tasks start at version 5.
- **Store:** add `forget_preview` and `forget(entity_id | None)` (`None` = everything). In one `write_transaction`, collect counts, paths, and reminder/session IDs before deleting. For a person, include other sightings that list them, and change those paths to `removed/<sighting id>`. Markers are never files; the API returns `snapshot_url: null`. Delete empty sessions. If COMMIT errors after closing its transaction, check what was saved, as `save_examples` does.
- **Files:** move the file part of `_clean_up` to `_clean_up_files()`, used at start-up and in job 2. Read the paths to keep under the store lock, but delete outside it. Also remove empty, unlinked close-up folders of missing entities. Check collected paths before and after to count deleted, missing and left; links and folders count as left. Live file writes use the same worker, so clean-up cannot delete a file being written. Only start-up deletes old rows.
- **Worker:** both jobs use `LiveMemory.submit`. A teaching save runs wholly before job 1 (and is deleted) or after it (and is refused). Running `PerceptionPipeline.forget` in job 1 also stops old gallery copies returning.
- **Session:** `LiveMemory` remembers its last `LiveSession`. If its row goes, job 1 sets its ID to `None`. The next sighting starts a new session, even if SQLite reuses the number.
- **Older pictures:** `LiveForget` in `api/live_forget.py` has `version` and `busy`. Each picture records `version` on arrival. It is old if `busy` is true or the version changed. Success adds one; failure does not. Do not use a clock: tests replace `live.monotonic`.
  - In `api/live.py`, check after getting `send_lock`, just before sending. An old picture gets one empty `Detections` answer. Check again before reminders, audience or saving. It may still help teach another item.
  - Earlier saves run before job 1. No new sighting save starts while `busy`.
- **Recognition:** under the pipeline lock, use `Gallery.remove`; clear X from `_items` and all of `_latest`. A new `Tracker.forget` clears only X's names. `None` clears everything. `refresh_prompts` logs only error types; the next picture retries. With no words left, give the model the placeholder `"object"`, but keep `Detector.prompts` empty so it detects nothing. The library may not accept an empty list.
- **Reminders:** hold `_change_lock` through job 1 and the event-loop clean-up, so late creates or edits cannot restore a reminder. Share `_change`'s task, shield and shutdown code. Clear waiting reminders, deliveries, queued copies and last-seen times.
- **Teaching:** call `ItemEnrolments.forget` before job 1 and after success. Stop X's teaching, or all teaching (including starting or saving) for everything. Clear old results with X's ID. Stopped teaching stays stopped, even if forget fails.
- **Messages:** clear queued audience batches, and stop sending one between messages. A message already being sent may finish. Add no extra headset message: its next answer already has no X.
- **No recognition loaded:** the pipeline and teaching may be missing; forget still works on the database, files and reminders.
- **Running reads** may finish, but cannot save X. The API cannot open removed pictures.

## Requests

Both need pairing and exactly `confirm=true`; a model's `confirmed` is ignored.

- `DELETE /api/entities/{id}`: unknown ID gives 404 `ENTITY_NOT_FOUND`; invalid ID gives 422.
- `POST /api/admin/forget-everything`: the page asks twice first.

Without confirmation, both return 409:

```json
{"error": {"code": "CONFIRMATION_REQUIRED", "message": "Confirm before forgetting.",
  "details": {"name": "Example", "type": "item", "counts": {}, "notice": null}}}
```

`counts` has `entities`, `fingerprints`, `sightings`, `reminders`, `files` and `other_sightings_without_picture`. `name` and `type` are null for everything. For a person, `notice` is sentences 2–4 of the approved wording.

Success returns 200:

```json
{"status": "finished", "counts": {}, "files": {"deleted": 0, "missing": 0, "left": 0}, "notice": null}
```

These actual counts add `sessions` and leave out `files`. Use `files_left` if files remain. Reports have no names and are not saved. Without memory, both routes return 503 `MODEL_NOT_READY`.

## Rules touched

- **Privacy:** forget, strangers stay unknown, store little, commands are data, nothing personal in git. No cloud. Logs contain only error types.
- **Experiments:** none; no training, evaluation or training files.
- **Speed:** `speed-4-fps`. On one laptop with the real detector and frozen model, the coordinator measures before and after the code, and during forget with 1,000 generated snapshots. Report medians and ranges, or "not measured". `speed-reminder`: existing tests check reminder behaviour, but do not measure the target.
- **Constitution:** tests first; the team lead sees these files before code (`AGENTS.md:71`). The spec's review steps apply. No merge during the training freeze.

## Tests

- **Version 4 only:** change `== 3` to `== 4` in `tests/memory/test_database.py`, lines 19, 31, 41, 114, 136 and 189.
- **Fake pipeline:** add `forget` and `refresh_prompts` to `ReminderPipeline` in `tests/api/conftest.py`.
- **Fake person:** insert a person, sighting and near entries directly. This tests deletion, not face recognition. 307 adds face data and recognised-person lists, and extends the test.
