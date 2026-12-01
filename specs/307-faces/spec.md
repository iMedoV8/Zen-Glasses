# Feature Specification: Faces

**Feature Branch**: `task/307-faces` · **Feature folder**: `specs/307-faces` · **Created**: 2026-12-02 · **Status**: Draft; the score cutoff is waiting for the team lead

**Input**: [Phase 3.6](../../docs/implementation-plan.md#phase-36-faces-code-task-307-second-review), task 307.

## In short

The wearer says or types "this is Sara", and the brain learns that face. Later it shows her name, saves when it saw her, gives reminders about her and answers "who did I see today?". Everyone else stays "unknown", and nothing of their own is saved. Both face models are **pretrained, not trained by us**.

**Words used here**: **fingerprint** = the 128 numbers SFace makes from a face. **Score** = how alike two fingerprints are (cosine similarity, at most 1). **Cutoff** = the lowest score that can give a name. **Live** = from the headset, not an uploaded video. **306** and **211** = those tasks' branches. Code paths are under `src/zen_glasses/`.

## Choices

**Needs the team lead's answer before code:**

- **Cutoff.** Recommended: start at **0.363**, the value in OpenCV's [SFace example](https://github.com/opencv/opencv_zoo/blob/48b10fa505aeb51fbd127fc60a5c660040e823b7/models/face_recognition_sface/sface.py). It has **not been measured** with our camera or team. Keep it in `configs/app.yaml`. Before the demo, test it live with teammates who agree, both taught and not taught. If a person gets someone else's name, raise it and test again.

**Approved by the team lead (2026-12-02):** download YuNet `2026may` and SFace `2021dec`. Both match OpenCV's official checksums and are kept outside git.

**Simple answers chosen by the coordinator (Claude), after the team lead asked for fewer policies:**

- **Save fingerprints, not face close-ups.** Keep them, with the date, until the person is forgotten. If SFace changes, people must be taught again, because there are no pictures to remake their fingerprints from.
- **Teach one face at a time, from 10 clear pictures within 10 seconds**, as for items. Use the tapped face, or the largest one. Each new fingerprint must match the first one. If not, stop and save nothing.
- **Name at most the 5 largest faces in a picture.** The rest stay "unknown", so a crowd cannot slow the live view.
- **Uploaded videos only look for items.** They never learn, name or save people.
- **Faces need a working live item detector and item model**, because they share its picture pipeline. If the face models cannot load, items still work.

## User Scenarios & Testing *(mandatory)*

1. **Learn a person (P1).** **Given** Sara's face is in view, **When** the wearer names her, **Then** after 10 clear pictures she is saved with the date, with no consent step (Decision 18). Her name still works after a restart.
2. **Name only if sure (P1).** **Given** Sara is taught, **When** her face scores at least the cutoff in 3 pictures in a row, **Then** her name appears and follows her face. A lower score, a tie or a lost face removes it.
3. **Strangers (P1).** **Given** someone was never taught, **When** they walk through, **Then** they are "unknown" at most. No record, fingerprint, sighting or snapshot of their own is saved. They may be in the background of someone else's snapshot or an item's close-up (Decisions 19 and 20).
4. **Who did I see? (P1).** **Given** Sara was seen today, **When** the wearer asks, **Then** the answer gives her name and the first and last times she was seen since midnight.
5. **Person reminder (P1).** **Given** a reminder for Sara, **When** she is named and stays in view for 1 second, **Then** it fires once, or as its repeat setting says.
6. **Forget a person (P1).** **Given** Sara is taught, **When** the wearer confirms, **Then** her fingerprints, sightings, reminders and every saved picture where the app recognised her are deleted (306's rule). A picture or teaching still in progress cannot bring her back.

### Edge cases

- **No face, a blurry one, or one under 64 pixels on its shorter side** while teaching: skip that picture. After 10 seconds, nothing is saved.
- **Two faces overlap, or the chosen face is lost:** stop rather than mix two people.
- **A name is already used:** `NAME_TAKEN`, unless `add_to_existing` is true and it belongs to a person. An item's name never becomes a person's.
- **One face is taught under two names:** the higher score wins. An exact tie gives no name.
- **One person cannot be two faces in a picture.** The higher score wins, and the other face is "unknown".
- **Wrong or missing face model:** never load a file whose SHA-256 is wrong. Faces stay off, items still work, and teaching a person returns `MODEL_NOT_READY`.
- **Unreadable fingerprints at start-up:** skip them and report only how many.

## Requirements *(mandatory)*

Covers `faces-learn-on-naming`, `faces-name-if-sure`, `faces-strangers-unknown`, `faces-who-today`, `remind-on-person`, and the person parts of `teach-start`, `forget-by-name` and `forget-delete-all` in [requirements](../../docs/requirements.md). Speech and typed commands come with 308 and 404, so this task adds only the requests they use. Pairing is required, and nothing goes to the cloud.

- **FR-001 Models.** Load YuNet and SFace only after their pinned SHA-256 values match. Show their state in `GET /api/health`. Never download them.
- **FR-002 Find and name.** Look for faces in every processed picture, even when no items are taught. Make recognition fingerprints only if someone is taught, and only for the 5 largest faces. Name a face only after 3 matching pictures in a row. Switching the item model does not clear people's names.
- **FR-003 Unknown faces.** Send `type: "person"`, `state: "unknown"`, no name or entity ID, and confidence 0. Never put a fingerprint or an unknown face's score in a message or log. A stranger's fingerprint is never saved, and is not kept after its picture. While teaching, make a fingerprint only for the chosen face, unless people are also being recognised.
- **FR-004 Teach.** `POST /api/enrolments` accepts `type: "person"`, without a `kind` (422 if sent). A person's `track_id` must be a face, and an item's must be an object. Face and object track IDs never clash. Only one item or person is taught at a time. Teaching progress stays in memory until all 10 fingerprints and the date are saved together, or none are.
- **FR-005 Sightings.** Save confirmed people live with whole pictures, using the same 10-second gap as items and SFace as the model. Every saved live picture lists **everyone recognised in it, including people**, because forget uses that list to find pictures to delete. A picture with only unknown faces saves nothing.
- **FR-006 Who did I see?** `GET /api/people/seen?since` returns each person seen live, with their name and first and last times. The default is midnight in the laptop's time zone.
- **FR-007 Reminders.** People use the same reminder rules, requests and limits as items.
- **FR-008 Forget.** Remove the person's fingerprints, face tracks, names, teaching and reminders, and everything else in 306's rule, from the database and memory. "Forget everything" does this for everyone. Fingerprint counts in the question and report include faces. Nothing from before forget can bring the person back, even after a restart.
- **FR-009 Speed.** Report live speed before and after, with 0, 1 and 5 faces. Face work never runs on the event loop or memory worker. The target is 4 or more pictures a second (**not yet measured**).

**Tests** use fake face models and drawn pictures, **never a real face or model**. Names match requirement tags, for example `test_faces_strangers_unknown_saves_nothing`. `test_forget_delete_all` is extended, not replaced.

## Documents to update

This pull request updates the face parts of `docs/system.md` (start-up, requests, teaching, reminders, live messages, tables and health) and Phase 3.6 in `docs/implementation-plan.md`. The example there uses YuNet `2023mar`, but OpenCV says that its OpenCV 5 engine needs `2026may` for pictures of different sizes. Our project has OpenCV 5.1.0. A check with made-up pictures ran `2026may` at 4 sizes. **It found no faces, as expected, so it says nothing about how well real faces are found.** Requirements do not change.

## Reviews

This task changes faces and forget, so `RULES.md:23` asks for a second review by both other teammates. The pull request says no teammate reviewed it, and the coordinator asks the team lead before merging. Before anything is built on this branch, its local checks must pass and it needs a review under the team lead's current review rules. An AI review is not a teammate review.

## Success Criteria *(mandatory)*

- **SC-001**: All tests pass, and existing tests change only where the [plan](plan.md#existing-tests-that-must-change) says.
- **SC-002**: With the real models, a teammate who agrees is named, someone who was not taught stays "unknown" and leaves no record of their own, and forget removes the teammate. The result and the cutoff used are reported. **Not yet tested.**
- **SC-003**: Live speed before and after is reported. If it falls below 4 pictures a second, stop and ask the team lead.

## Assumptions

- 306 and 211 are on this branch. Their remaining speed checks (T014) do not block this code.
- Friends only need to give a simple yes before their face is taught or tested (task 126). Do not save test pictures anywhere else. Forget everyone who was taught for the test when it ends.
- Recordings, voice data and the final object model are not needed for this code.
