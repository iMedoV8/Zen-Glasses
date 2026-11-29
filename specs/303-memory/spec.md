# Feature Specification: Memory

**Feature Branch**: `task/303-memory` (built on `task/303-snapshot-rule`; must not merge before it) · **Feature folder**: `specs/303-memory` · **Created**: 2026-11-29 · **Status**: Done

**Input**: Phase 3.4, task 303: "Memory in `src/zen_glasses/memory/` following `docs/system.md` §4 (what the brain stores): the SQLite database with migrations, the store, sightings (`where-log-sightings`), last seen with honest wording, "last seen … at …", never "it is there now" (`where-last-seen`), the sightings list for the memory page, small snapshots only at events with 7-day retention (`privacy-no-video-stored`), all-or-nothing writes and generated file names (`reliable-demo-twice`, `security-upload-checks`). Endpoints from `docs/system.md` §3.1 for sightings and last seen. Answers in under 200 ms with 10,000 sightings."

## In short

When the glasses are sure they see one of the wearer's items, the brain saves when, how sure it was, where in the picture, what else it recognised there, and a small snapshot of the whole picture ([Decision 19](../../docs/design.md#decisions)). It then answers "where did I last see it?" without ever claiming the item is still there. Anything older than 7 days is deleted when the brain starts.

## User Scenarios & Testing *(mandatory)*

1. **Log.** A picture with a confirmed item saves one sighting and one snapshot. The same item is saved at most once every 10 seconds, also after a reconnect or restart. "Not sure" objects are never saved and never cause a snapshot.
2. **Last seen.** The answer is "Last seen at 08:12 near the laptop." when it was today, and "Last seen on 26 November at 08:12." on another day, in the laptop's local time. With no sighting: "I haven't seen the charger in the last 7 days." It never says where the item is now.
3. **List.** `GET /api/sightings` filters by item, type and time, newest first.
4. **Never slow the live view.** The detections are sent first and the sighting is saved afterwards. While a save is still running, the next one is skipped, and a later picture tries again. A failed save never stops the live view.
5. **All or nothing.** If saving the file or the row fails, neither remains. After a crash, the next start deletes any snapshot file that has no row.
6. **Retention.** When the brain starts, it deletes sightings and snapshots older than 7 days, and sessions with no sightings left. It keeps the newer ones.
7. **Safe start.** A database from a newer version, or a damaged one, stops the start with a clear message. It is never replaced or changed, apart from SQLite's normal recovery after a crash.

## Requirements *(mandatory)*

| Requirement | Defined in | Shown to be met by |
|---|---|---|
| `where-log-sightings` (items; people come with task 307), `where-last-seen`, `privacy-no-video-stored` | [docs/requirements.md](../../docs/requirements.md) | Tests with a fake clock and temporary folders |
| `reliable-demo-twice`, `security-upload-checks`, `privacy-stays-on-laptop` | [docs/requirements.md](../../docs/requirements.md) | Tests: failures halfway, generated names only, no private data in logs |

- **FR-001 Database** (`memory/database.py`): plain `sqlite3` with `?` placeholders, in `data/zen.db` (setting `data_dir`, default `data`). Numbered migrations use `PRAGMA user_version`; each one happens completely or not at all. Foreign keys and `secure_delete` are on. The data folder can be opened only by its owner (mode 700, on macOS and Linux).
- **FR-002 Tables**: `entity`, `capture_session`, `sighting` and `sighting_other` (the other things recognised in the picture, stored as entity IDs, nearest first). The database checks the limits in [system §4](../../docs/system.md#4-what-the-brain-stores): name 1–60 characters and unique whatever the capitals (also outside English), type, confidence and box 0–1. Deleting an entity deletes its sightings and its entries in `sighting_other`. Other tables come with the tasks that need them.
- **FR-003 Store** (`memory/store.py`): `MemoryStore` with `last_sighting(entity_id)` as in [system §2](../../docs/system.md#2-code-folders), adding and reading entities, saving a sighting, listing sightings and sessions. It can be used from several threads. It never loads a model and knows nothing about HTTP.
- **FR-004 Snapshots** (`memory/snapshots.py`): the whole picture, at most 640 px on its longer side and never enlarged, as a new JPEG without metadata, at `snapshots/YYYY-MM-DD/<uuid>.jpg` (UTC date, random name). It is written to a temporary file first and then renamed. Clean-up touches only files with generated names inside the snapshots folder and never follows links.
- **FR-005 10-second rule**: compared with the item's last *saved* sighting. A laptop clock that is set back must not block new sightings for long, nor let one be saved on every picture.
- **FR-006 API**: `GET /api/entities/{id}/last-seen`, `GET /api/sightings?entity_id&type&since&until&limit` and `GET /api/snapshots/{date}/{file}`. All need the token. `limit` is new: default 100, at most 500. `since` and `until` need a time zone. An unknown entity or snapshot gives `ENTITY_NOT_FOUND` (404). A snapshot is sent only if a sighting row names it, and only as a JPEG. Every API answer carries `Cache-Control: no-store`, so the browser keeps no copies.
- **FR-007 Sessions**: a headset connection that saves at least one sighting gets one `capture_session` (device, mode, start, end).
- **FR-008**: Fake mode opens no database and saves nothing. `/api/health` says `"database": "ready"` when it is open. Without a database, the memory routes answer 503.
- **FR-009**: Logs never hold names, file names, pictures or database values: only the kind of error.

## Success Criteria *(mandatory)*

- **SC-001** Tests cover every scenario, with no models, no network and no pictures of people.
- **SC-002** With 10,000 sightings, last seen and the list each take under 200 ms (a test; the measured times go in the pull request).
- **SC-003** `make check`, `make smoke`, `make security` pass.

## Out of scope

Teaching and fingerprints (304), reminders and forget (305, 306), people (307), sending anything to the cloud (308), up-close events (310). The two open questions under Decision 19 are not decided here: no code here sends a snapshot to the cloud.
