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

## Follow-up: teach well (team lead, 2026-12-04)

**Why.** In the first live test on the iPhone in the VR box, teaching started and then stopped after about 5 seconds. The detector loses an object for a moment while it is turned, and the old rules failed teaching on the fourth missed picture (under 1 second at 4 pictures a second) or when the object came back with a new track number. The team lead decided that **time does not matter; teaching well does**. The wearer may take longer and show the object from several sides.

These rules replace scenario 2's gap rules and scenario 5's time limit, for **items only**. Teaching a person (task 307) keeps its rules.

1. **A gap pauses, it does not fail.** When the object is not seen, the count waits. When a box of the taught kind comes back near where the object was last seen, or on the centre dot, it is checked against the close-ups already collected (fingerprints, in memory). It must match on 2 pictures in a row before teaching continues, even with a new track number. A box that does not match is never used. If two boxes could be the object, the count waits and the wearer hears "Put just that item back on the dot."
2. **Progress keeps it going.** Teaching continues while good close-ups keep arriving. It fails after **30 seconds without a new close-up**, or after **3 minutes** in total. The numbers are starting values and have not been measured.
3. **Different views.** A close-up whose fingerprint is almost the same as one already kept is skipped. Each skipped picture has a reason, and the wearer sees and hears a short hint when the reason changes: too small → "Hold it closer", blurry → "Hold it still", same view → "Turn it a little", not found → "Put it back on the dot".
4. **Cancel.** "Cancel teaching" or "stop teaching" ends the attempt. Nothing is saved, even if a picture arrives late.
5. **Live message.** The `enrolment` message gains an optional `hint` (`too_small`, `blurry`, `same_view`, `lost`, `two_items`), sent only when it changes.
6. **Teaching log.** At the end of each attempt the brain prints one line with counts only: pictures seen, close-ups kept, pictures skipped for each reason, the longest gap and how it ended. Never names, kinds, pictures or fingerprints (FR-006).

Privacy is unchanged: skipped pictures and fingerprints stay in memory, and only the 10 kept close-ups are saved, on success (Decision 20). Failing or cancelling saves nothing.

## Follow-up: steady live view (team lead, 2026-12-04)

Covers [`teach-start` and `teach-no-retraining`](../../docs/requirements.md#3-teach-a-new-item),
[`voice-fixed-commands`](../../docs/requirements.md#6-voice-assistant),
[`speed-4-fps`](../../docs/requirements.md#14-speed-targets) and
[`reliable-demo-twice`](../../docs/requirements.md#15-privacy-security-and-reliability).

1. The detector keeps answering with its current words while a background worker prepares new ones. It loads the text model once and reuses each word's fingerprint. Teaching shows `preparing` ("Getting ready…") while it waits. This wait does not use the idle limit.
2. The headset gets a heartbeat every second and a frame ID on each frame reply. A busy reply tells it when to retry. Each socket has a bounded writer and closes if a write stalls for five seconds.
3. Item teaching pauses for up to ten seconds after disconnect, within the three-minute limit. Old connections cannot add examples. The next connection gets the latest versioned teaching status, including a result from the last thirty seconds. Face teaching keeps its disconnect rule.
4. A clear same-track return within 0.6 seconds can continue if the boxes overlap. Other returns need two identity matches using the model chosen at the start, the kept views, and the first two views as a trusted reference. The winner must lead the other candidate by at least 0.05.
5. Check sharpness at the crop's original size. Keep sharp plain objects and reject motion blur. The teaching log counts why pictures were skipped and records median and maximum frame times.
6. "Cancel this teaching", "stop this teaching", "cancel teaching", "stop teaching" and "stop learning" cancel the item attempt the command started with. "Cancel" and "stop" work during collection or preparation with no pending delete. Cancel does not wait behind a slow voice turn.
