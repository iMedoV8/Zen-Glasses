# Feature Specification: Forget

**Feature Branch**: `task/306-forget` · **Feature folder**: `specs/306-forget` · **Created**: 2026-12-01 · **Status**: Draft; choices settled

**Input**: [Phase 3.5](../../docs/implementation-plan.md#phase-35-reminders-and-forget-code-tasks-305-and-306-second-review), task 306.

## In short

After a clear "yes", the brain forgets an item, person or everything and reports it.

**Words used here**: **X** = what is forgotten. **Near list** = others named in a sighting's picture. **Older** = received before forget. Code paths are under `src/zen_glasses/`.

## Choices (2026-12-01)

The team lead chose B for people and approved the wording below. The coordinator (Claude) chose the simple answers for everything else, after the team lead asked for fewer policies.

- **Person:** delete their record, fingerprints, sightings, reminders and every saved picture where recognised. Keep items' close-ups and fingerprints.
- **Item:** delete its record, fingerprints, close-ups, sightings, their snapshots and reminders. Other pictures may still show it.
- X's name inside other names or reminders stays.
- **Files:** save the database, then delete files (`docs/implementation-plan.md:2576`).

## User Scenarios & Testing *(mandatory)*

1. **Forget (P1).** **Given** X is in view, **When** the wearer confirms, **Then** the next detection result has no X, even after a model switch or restart.
2. **Ask first (P1).** **Given** X exists, **When** `confirm=true` is missing, **Then** nothing changes and `CONFIRMATION_REQUIRED` returns X's name, type, counts and any FR-006 notice. A model's `confirmed` is never a "yes".
3. **File error (P1).** **Given** a file cannot be deleted, **When** forget ends, **Then** X stays forgotten, the report says so and the next start retries.
4. **Forget everything (P2).** **Given** the page asked twice, **When** it sends `confirm=true`, **Then** all memory and waiting work go. Without it, nothing changes. Pairing, settings and models stay. Voice/models cannot start it.

## Requirements *(mandatory)*

Covers `forget-by-name` (brain only), `forget-delete-all` and `reliable-demo-twice` in [requirements](../../docs/requirements.md). Pairing required; no cloud.

- **FR-001 Pictures.** Each sighting has its own file (`memory/store.py:484`). For a person, delete files for their sightings and sightings whose near list names them. Find these before their near entries are deleted (`memory/database.py:50`).
- **FR-002 Other sightings** stay when their picture goes. Paths cannot be empty (`memory/database.py:42`), and rebuilding `sighting` could delete near entries (`memory/database.py:49,188-195`). So store a unique "removed" marker and return `snapshot_url: null` (`api/memory.py:46`). The old path would make start-up keep leftovers (`memory/store.py:189-192`).
- **FR-003 Save, then delete.** One transaction makes all database changes, including deleting empty sessions. If it fails, keep X and its files. If unclear, check before reporting. Start-up retries files no row names and removes forgotten entities' empty close-up folders. Count non-normal files as not deleted; today they are skipped silently (`memory/snapshots.py:86-89`).
- **FR-004 Memory.** Remove X from galleries, item lists, tracks, latest boxes, reminders, unsaved deliveries, audience queues, active teaching and old results. Other teaching continues. Clear detector words nothing else uses, including the last (`perception/detect.py:72-92`).
- **FR-005 Older work.** Check before using its result. Discard older unsaved snapshots and audience pictures. The headset gets one answer per picture, without X. Gallery copies (`perception/pipeline.py:129-146`), teaching, reminder changes (`api/live_reminders.py:97-122`) and unfinished requests cannot bring X back. Sends already started may finish. If a connected headset's session is deleted, its next sighting starts a new one (`api/live_memory.py:66-73`).
- **FR-006 Report** records and files deleted, and files left. Logs contain no names or file names. For people, the question and report include wording sentences 2–4 below.
- **FR-007 Never reuse entity IDs**, even after restart or forgetting everything. SQLite can reuse the newest (`memory/database.py:13`). Use a counter table: rebuilding `entity` could delete linked rows (`memory/database.py:34,50,64,77`).
- **FR-008 Speed.** Deleting files never blocks the live view.

**Test** (`test_forget_delete_all`), using fake models and drawn pictures: make an item and fake person with all current data. Add the person directly, because the store refuses person sightings (`memory/store.py:458-461`), and to two items' near lists.

1. Forget each. Check the database, files in all subfolders, memory, live results and a restart.
2. Items' sightings stay without pictures; unlisted snapshots, other close-ups and fingerprints stay.
3. Pause detection, teaching, reminder and sighting work during forget; X must not return.
4. Test a failed database save, an undeletable file, a crash after saving, ID reuse, a connected headset and confirmations.

**Later tasks** extend forget, its report and this test:

- **307:** delete face data and other files saved about a person; list everyone recognised with each snapshot.
- **310:** add up-close events; list recognised people with their pictures; delete matches.
- **211:** likewise for video; stop older jobs, delete uploads.
- **308–309:** require a separate "yes", never from a model; show FR-006's notice; clear X from conversations and block late answers.
- **404–406 (pages):** show question, notice and report; clear X and deleted pictures; ask twice for everything (406).

## Documents to update

This pull request updates these. Approved wording for people:

> Forgetting a person deletes their fingerprints, sightings, reminders and up-close events, plus every saved picture where the app recognised them and any other file it saved about them. They may still be visible in pictures where the app did not recognise them. Snapshots are deleted at the first brain start after 7 days. Teaching close-ups are kept until their item is forgotten. The app says this before deleting and in its report. A test proves that nothing else about them remains.

For items, use the choice above.

- **Rules:** `RULES.md:17`, `AGENTS.md:94`, `.specify/memory/constitution.md:21`, `docs/requirements.md:35-36,98-99,174`, `docs/README.md:51,453`, `docs/design.md:37,164` (and Decisions table).
- **Plan:** `docs/implementation-plan.md:2103,2543,2547,2557,2582-2613,2638,2676,3544,3593,3606`.
- **System and demo:** `docs/system.md:130,145,184-203,386,388-389,398-405,422,522,540,569`, `docs/demo-and-report.md:33,51`.
- **Data:** `docs/training-and-data.md:212,229`. Line 212 promises deletion within 24 hours; correct it.

## Reviews

`RULES.md:23` is unchanged. Before building on this branch: local checks and review by a different AI model. The pull request says no teammate reviewed it; the coordinator asks the team lead before merging.

## Success Criteria *(mandatory)*

- **SC-001**: All tests pass. Live speed is reported before and after (not yet measured).
