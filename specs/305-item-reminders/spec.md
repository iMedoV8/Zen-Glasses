# Feature Specification: Item reminders

**Feature Branch**: `task/305-item-reminders` · **Feature folder**: `specs/305-item-reminders` · **Created**: 2026-11-29 · **Status**: Draft

**Input**: Phase 3.5, task 305: "Reminders on items (`remind-on-item`, `remind-fire`, `remind-right-lookalike`, `speed-reminder`): the reminder engine following `docs/system.md`; a reminder on one bottle fires only for that bottle, never its lookalikes; the reminder endpoints from `docs/system.md` §3.1; the `reminder` WebSocket message."

**The team lead's decisions, 2026-11-29** (recorded in the first commit of this branch, before any code):
1. A repeating reminder shows again only after its item has been out of view for 5 minutes.
2. The 1 second starts at the first of the matches in a row. Nothing fires before the third.
3. A reminder created while its item is in view shows right away. The demo script now has the TA step out before the reminder is created.

## In short

The wearer adds a note to an item. When the brain has recognised exactly that item for 1 second, it sends the note to the headset and audience pages once. A repeating reminder can be sent again only after its item has been out of view for 5 minutes.

## User Scenarios & Testing *(mandatory)*

1. **Create.** `POST /api/reminders {"entity_id": 3, "text": "Pack the charger", "repeat": false}` returns 201 and the reminder. `repeat` is optional and starts as false. The text is trimmed, has 1–280 characters and no control characters. An unknown item gives `ENTITY_NOT_FOUND` (404). A person gives `VALIDATION_ERROR` (422) until task 307.
2. **Fire.** A waiting reminder fires when its item's name is confirmed in this picture and at least 1 second has passed since the first match of that track's current run. A miss, another name, a new connection or an object-model switch starts a new run. Times are when pictures reach the brain, on a clock that cannot jump. If the item has already been recognised for 1 second, a new reminder fires on the next picture that confirms it.
3. **Right item.** Only the confirmed item's own ID fires its reminder. A box that is "not sure", or named as another item, never does. These tests use fake models; the planned trial measures real lookalikes.
4. **Once.** All waiting reminders for the item that are due are sent in one go, oldest first. One that does not repeat becomes `delivered` after it has been sent to the headset. If the send fails, it stays `pending`.
5. **Crashes and failed saves.** The brain sends first and saves second. A crash in between can show a reminder twice, but cannot lose it. If saving fails while the brain runs, that does not send the reminder again, and the save is tried again with a later picture and when the brain closes. A repeating reminder can still fire again under scenario 6; its newer delivery time then replaces the unsaved one. This order is an engineering choice. It is reported in the pull request.
6. **Repeat.** A repeating reminder stays `pending` after it fires, and its delivery time is saved. It can fire again only when its item is confirmed at least 5 minutes after the last picture that confirmed it. Every confirmed picture counts, even if no sighting was saved. Time without a headset counts as out of view. The brain only knows what it recognises, so an item it cannot recognise also counts as out of view.
7. **Restart.** A repeating reminder that has already fired waits until its item has been out of view for 5 minutes since the brain started. It can come later than needed, but never too soon. A reminder that has not fired needs no wait.
8. **Manage.** `GET /api/reminders` lists them, oldest first, with an optional `status`. `PATCH` changes `text`, `repeat` or `status`, and needs at least one of them. `DELETE` returns 204. Both return `ENTITY_NOT_FOUND` (404) for an unknown ID. A request can set the status to `pending`, `dismissed` or `cancelled`. Only the brain sets `delivered`.
   - Setting `pending` clears the delivery time: the reminder counts as never fired, even if it was already pending.
   - Turning `repeat` on for a `delivered` reminder makes it `pending` and keeps its delivery time, so it follows the 5-minute rule.
   - Turning `repeat` off for a `pending` reminder that has fired makes it `delivered`.
   - If one request also sets `status`, that status wins.
9. **Changes while firing.** After a request has been answered, the old version is never sent. A delivery saved late never undoes a newer change. A message already being sent cannot be taken back.

## Requirements *(mandatory)*

| Requirement | Defined in | Shown to be met by |
|---|---|---|
| `remind-on-item` (by request; typing and voice come with task 308) | [docs/requirements.md](../../docs/requirements.md) | Tests |
| `remind-fire` for items (the message; its card and speech come with task 404) | [docs/requirements.md](../../docs/requirements.md) | Tests with a fake clock |
| `remind-right-lookalike` | [docs/requirements.md](../../docs/requirements.md) | Tests that only the matching ID fires. The trial measures real lookalikes |
| `speed-reminder` | [docs/requirements.md](../../docs/requirements.md) | One measurement with the real detector and frozen model. The trial measures the phone |
| `reliable-demo-twice`, `privacy-stays-on-laptop` | [docs/requirements.md](../../docs/requirements.md) | Tests: migration, restart, failures, private logs |

- **FR-001 Engine** (`reminders/engine.py`): no HTTP, no SQL, and its clock is passed in. It keeps the waiting reminders in memory and is used only on the event loop. Processing a picture never waits for the database.
- **FR-002 Run time** (`perception/`): the tracker also keeps when the current run's first match arrived. Pages never receive this time.
- **FR-003 Sending**: after the detections, through the headset connection's own sender, with `speak: true` and the item's name. Each audience page keeps its unsent reminders in order, up to 20. Beyond that it drops the oldest. A slow page never delays the headset, and a newer reminder or picture never replaces an unsent one.
- **FR-004 Saving**: migration 3 adds the table `reminder`. Deleting an item deletes its reminders. Saving a delivery is never skipped because a sighting is being saved, and it changes the row only if nobody has edited it since it was sent. Migrations 1 and 2 stay unchanged.
- **FR-005 API**: every route needs the token and returns `Cache-Control: no-store`. A reminder is `{"id", "entity_id", "text", "status", "repeat", "created_at", "delivered_at"}`. IDs go up to 2^63 − 1; anything else gives `VALIDATION_ERROR` (422). Without a database, as in fake mode, the routes return `MODEL_NOT_READY` (503).
- **FR-006 Privacy**: reminder text and names never appear in logs and never go to the cloud.

## Success Criteria *(mandatory)*

- **SC-001** Tests cover every scenario with no real weights, network or pictures of people.
- **SC-002** With the real detector and frozen model: only the right item fires its reminder, it fires once, and it is still `delivered` after a restart. The time from sending the first matching picture to receiving the reminder is reported over several tries with its median and range. It is not the phone trial and not an accuracy result.
- **SC-003** `make check`, `make smoke` and `make security` pass.

## Documents that differ

- The requirements call a reminder "waiting"; `docs/system.md` calls the same status `pending`. The API and database use `pending`, as in `docs/system.md`. Text for people says "waiting".
- The plan's Phase 3.5 heading asks for a second review of tasks 305 and 306. `RULES.md` asks for one only for forget (306). On 2026-11-29 the team lead decided to continue without the team's review, so neither version delays this task. The pull request reports the difference and claims no review.

## Out of scope

People (307), voice (308), the card and reading it aloud (404), the memory page (406) and forget (306). Forget must also remove an item's reminders from the engine, including any waiting for an audience page or for their delivery to be saved.
