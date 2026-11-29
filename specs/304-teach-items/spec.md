# Feature Specification: Teach a new item

**Feature Branch**: `task/304-teach-items` · **Feature folder**: `specs/304-teach-items` · **Created**: 2026-11-29 · **Status**: Draft

**Input**: Phase 3.4, task 304: "Teach a new item (`teach-start`, `teach-no-retraining`): the enrolment service for items, following `docs/system.md`; it collects about 10 crops over a few seconds, adds their fingerprints to the gallery and the database, and handles a name that already exists. Endpoints `POST /api/enrolments` and `GET /api/enrolments/{id}`."

**The team lead's decisions, 2026-11-29** (recorded in the first commit of this branch, before any code): the close-ups are kept until the item is forgotten ([Decision 20](../../docs/design.md#decisions)), and a new name appears on the third matching picture in a row.

## In short

The wearer names an object in view. The brain follows that one object for up to 10 seconds, keeps 10 good close-ups, and saves them with their fingerprints for every loaded model. It looks for the item from the next picture, without training. When a model changes, the brain makes new fingerprints from the saved close-ups when it starts.

## User Scenarios & Testing *(mandatory)*

1. **Teach.** `POST /api/enrolments {"name": "my charger", "type": "item"}` starts teaching. After 10 good close-ups the status becomes `learned`. From the next picture the item can match, and its name appears on the third match in a row.
2. **What is learned.** With a `track_id`: that object, if it is in the latest picture. Otherwise: the object of the taught kind whose box is nearest the centre of the first picture that shows one. The object never changes after that. If it stays out of view for longer than the tracker allows, teaching fails. After a shorter gap, teaching continues only if no other object of that kind has been seen since it started. Otherwise it fails, because the tracker could have moved to the other object. A picture in which more than one box of that kind could be the object is skipped and counts as a gap, so teaching then fails instead of risking the wrong object.
3. **Kind.** `kind` says what the detector looks for. Without it: the kind of the tapped object, or else the last word of the name ("my charger" → "charger"). A kind that does not match the tapped object is refused. If teaching fails, the new kind is forgotten again.
4. **Name taken.** A name already used by an item or person gives `NAME_TAKEN` (409). With `"add_to_existing": true`, the close-ups are added to that item, which keeps its name and kind. A person's name can never be used for an item. Names are compared as in task 303 (capitals and Unicode forms do not matter).
5. **Good pictures.** The object's box must be at least 64 pixels on its shorter side. Its close-up (256 × 256) must have a sharpness (Laplacian variance) of at least 50. Both are the plan's starting values and have **not** been measured. Fewer than 10 good close-ups within 10 seconds of the first processed picture: teaching fails and nothing is saved. If no picture arrives for 10 seconds, it also fails.
6. **All or nothing.** If anything fails (a file, the database, a model, a disconnect, a name taken meanwhile), no row, file or detector word is left, and the gallery does not change. `learned` is reported only after the new item is in the gallery.
7. **Restart and changed models.** At start, saved items return to the gallery of every loaded model. If a model has no fingerprints for an item, or its weights or image size changed, the brain makes them from the saved close-ups. Fingerprints made by different weights or settings are never compared. If a close-up cannot be read, the others are still used, and the terminal says how many failed (never which item).
8. **Live view.** Pictures keep getting answers while the item is saved. Only one item is taught at a time; a second request gets `VALIDATION_ERROR` (409). Switching the object model during teaching changes nothing: all loaded models learn the item.

## Requirements *(mandatory)*

| Requirement | Defined in | Shown to be met by |
|---|---|---|
| `teach-start` (items; voice comes with task 308, people with 307), `teach-no-retraining` | [docs/requirements.md](../../docs/requirements.md) | Tests with fake models and a fake clock; one run with the real detector and frozen model |
| `mine-model-switch` (each model has its own examples), `mine-name-only-if-sure` | [docs/requirements.md](../../docs/requirements.md) | Tests |
| `reliable-demo-twice`, `security-upload-checks`, `privacy-stays-on-laptop`, `privacy-no-video-stored` | [docs/requirements.md](../../docs/requirements.md) | Tests: failures at each step, restart, generated file names, private logs |

- **FR-001 Service** (`enrolment/items.py`): the states `collecting`, `saving`, `learned` and `failed`, with a plain message. No HTTP, and no SQL of its own. The last 20 results are kept in memory.
- **FR-002 API**: `POST /api/enrolments` (202) and `GET /api/enrolments/{id}` both return `{"id", "status", "message", "collected", "wanted", "entity_id"}`, and both need the token. IDs are random (`en_…`). Type `person` gives `VALIDATION_ERROR` until task 307. No detector, no object model or no database gives `MODEL_NOT_READY` (503). An unknown ID gives `ENTITY_NOT_FOUND` (404). The `enrolment` message of [system §3.2](../../docs/system.md#32-live-messages-websocket) goes to the headset and the audience pages when the status changes.
- **FR-003 Following** (`perception/`): the pipeline adds the new kind to the detector's words, chooses the object and follows its track. It still knows nothing about the database or HTTP. Fingerprints are made in the existing picture thread, a few with each picture, so two threads never use the models at the same time and there is no long pause at the end.
- **FR-004 What is saved**: a migration adds the table `example` (entity, close-up file, model name, model key, fingerprint). The **model key** is a hash of everything that changes a fingerprint: the weights' sha256, the backbone or model kind, the image size and the fingerprint length. A row exists once per close-up and model key. Close-ups are JPEGs without metadata at `examples/<entity_id>/<uuid>.jpg`. The fingerprint is made from the saved JPEG read back, so making it again later uses exactly the same picture.
- **FR-005 Files**: writing, reading, link checks and cleaning up use the same code as the snapshots. At start, generated close-up files without a row are deleted. Clean-up never touches other files, and the 7-day rule never deletes close-ups.
- **FR-006 Privacy**: names, kinds, pictures and fingerprints never appear in logs. Close-ups have no route and are never sent to a page or the cloud.

## Success Criteria *(mandatory)*

- **SC-001** Tests cover every scenario with no real weights, no network and no pictures of people.
- **SC-002** With the real detector and frozen model on the laptop: teach, restart, recognise again. The time to teach, and the longest wait for an answer while teaching, are measured and reported. They are not results about accuracy.
- **SC-003** `make check`, `make smoke` and `make security` pass.

## Out of scope

People (307), voice (308), forget (306), and the pages (tasks 402–406). Forget must also remove close-ups, fingerprints and unused detector words. It must also make sure that a deleted item's ID is never used again, because SQLite can reuse the highest ID, and an old message or a save still running could then be about the wrong item.
