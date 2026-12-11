# Feature Specification: Video search

**Feature Branch**: `task/211-video-search` · **Feature folder**: `specs/211-video-search` · **Created**: 2026-12-01 · **Status**: Decisions recorded; building has started

**Input**: Phase 2.7, task 211 (`docs/implementation-plan.md:1897`)

## In short

The presenter uploads a short video. The laptop says when each taught item was last clearly seen **in that video** and shows the picture. Then it deletes the video. The live view keeps working.

**Words** (more in the [word list](../../docs/README.md#10-words)): *video time* is the time since the video started. *Confirmed* means 3 confident matches in a row. *306* means task 306's reviewed branch.

## Decisions

**The coordinator chose the recommended answers on 2026-12-01. They are not separate answers from the team lead.** They follow the team lead's direction for this local course project tested with friends: fewer policies and more building.

1. **Temporary video:** allowed. Delete it after success or failure, and at the next start. `RULES.md:19` ("never video") will be updated separately, and that must merge first.
2. **Time:** `seen_at` is when the upload finished. `video_offset` is the video time.
3. **Live memory:** videos do not change live "last seen" or its 10-second rule. The sightings list marks them.
4. **Saved pictures:** save one sighting and one snapshot per item, from its last confirmed picture.
5. **Headset in use:** pause new video pictures.
6. **Cancel button:** none for now.
7. **Reading videos:** use a thread in the brain, and only the presenter's own videos.

## User Scenarios & Testing *(mandatory)*

All are Priority 1.

### User Story 1 - Upload safely

**Independent Test**: Upload good, wrong, too-large and unfinished files.

1. Only a paired page can upload. Allow one video at a time: MP4 or MOV, at most 200 MB and 2 minutes.
2. Check the first bytes, and count the size as data arrives. Use a random file name.
3. Delete the video after success or failure, and at the next start. An unfinished search becomes `failed` and does not run again.

### User Story 2 - Find an item

**Independent Test**: Search a synthetic video with fake models.

1. Look at 4 pictures per second. Fail if the video ends early.
2. Save all results together, or none. Answers work after a restart.
3. Give the item's last confirmed video time and snapshot, or say "I have no clear sighting of the charger in this video."

### User Story 3 - Keep the live view working

**Independent Test**: Hold the video thread in the middle of a picture, and send 3 live pictures.

1. All 3 get answers. Video has its own pipeline, tracks and match counts.
2. Live pictures do not wait for video to load models or change search words.
3. No new video picture starts while the headset is in use.

### User Story 4 - Keep live memory correct

**Independent Test**: Save live and video sightings of the same item.

1. Videos do not change live "last seen" or its 10-second rule, or trigger reminders.
2. Video results are deleted at the first start more than 7 days after upload.

### User Story 5 - Forget an item

**Independent Test**: Forget an item during its search. **This needs 306.**

1. Stop the search and delete its upload first. If this fails, forget changes nothing and reports an error.
2. Then delete the item's video data. A stopped search cannot add it again. "Forget everything" removes all video data.
3. Use 306's rules for reused IDs and people in snapshot backgrounds (`docs/design.md:164`).

## Known risks

Video shares the laptop's CPU, so it could slow the live view (not measured yet). A harmful video could crash or take over the brain. A stuck video reader cannot be stopped, so uploads **and forget** would not work until restart. Strangers get no record of their own, but can be in a snapshot's background. Nothing goes to the cloud. Task 308 decides about video snapshots (`docs/design.md:163`).

## Requirements *(mandatory)*

From [docs/requirements.md](../../docs/requirements.md):

| Requirements | Story |
|---|---|
| `security-upload-checks`, `security-pairing-code`, `privacy-no-video-stored` | 1 |
| `video-last-seen`, `mine-name-only-if-sure`, `where-log-sightings`, `faces-strangers-unknown`, `reliable-demo-twice` | 2 |
| `speed-4-fps` | 3 |
| `where-last-seen`, `remind-fire` | 4 |
| `forget-by-name`, `forget-delete-all` | 5 |

This follows Decision 19 (whole-picture snapshots). **Nothing merges during the rung 5 freeze** (Decision 21 (how rungs 5 and 6 are run)).

## Success Criteria *(mandatory)*

- **SC-001**: Synthetic tests cover all five stories.
- **SC-002**: Live speed, memory and search time are measured on the demo laptop.

**Not included:** pages (task 406), people (307), and cloud or voice (308).
