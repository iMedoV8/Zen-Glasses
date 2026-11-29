# Implementation Plan: Memory

**Branch**: `task/303-memory` | **Date**: 2026-11-29 | **Spec**: [spec.md](spec.md)

## In short

```text
detections sent → a save is running? yes: skip · no: in a worker thread
   item saved < 10 s ago? yes: skip · no: temporary JPEG → rename → insert the rows (one transaction)
                                           any failure: delete the file, keep no row
start: open and migrate → delete rows older than 7 days → delete their files → delete files without a row
```

## Decisions

- **Order of writing:** file first, then the rows. A crash in between leaves a file without a row, and the next start removes it. The other order could leave a row that points to nothing.
- **Order of deleting:** rows first, then files. A file that could not be deleted has no row, so the next start tries again.
- **One connection, one lock, SQLite's normal journal:** simple, and fast enough for one wearer. `secure_delete` overwrites deleted rows in the database file. It cannot erase backups or copies that the disk itself keeps.
- **Time:** fixed-width UTC text (`2026-11-29T08:12:03.123456Z`), so text order is time order. Local time is used only in answers.
- **10 seconds:** compare with the item's most recently *inserted* row and use the absolute difference, so a clock that is set back neither blocks nor floods.
- **"Near":** up to 2 other recognised things in the same picture, nearest box centres first. "Near" means "in the same picture".
- **Damaged or newer database:** stop the start. Starting without memory would skip the 7-day clean-up, and replacing the file would destroy the wearer's memory.
- **Clean-up happens only at start,** as the requirement says. A brain left running for more than 7 days keeps older sightings until it restarts. The pull request says so.

## Constitution Check

- Tests first; a fake clock and temporary folders. No new dependency.
- Privacy: "store little" (one small snapshot per sighting, 7 days), "strangers stay unknown" as changed by Decision 19, "nothing personal in git" (`data/` is ignored). Snapshots can show strangers, so **both other teammates review this task before it merges**, as with the rule change.
- Experiments: none. Speed: memory answers under 200 ms (measured); the live view never waits for a save.

## Found in the review (2026-11-29)

- **No copies of the database.** The first version checked a copy when a crash had left a half-finished change. A second crash during that check left the copy on disk for good (reproduced), where "forget" could not find it. SQLite now recovers the real file itself before the checks. So after such a crash, even a newer or damaged database gets SQLite's normal recovery before it is refused; nothing else in it changes.
- **Sessions** are deleted with their last sighting, because they say when the glasses were used and on which device.
- **Snapshots** are flushed to disk before they get their final name and before the database mentions them.
- **Simple link checks** replaced low-level folder handling, including Windows code that nobody had run. Links are refused just before use, and the folder is open only to its owner. Windows is not tested.

## Checked with real files (M5 MacBook Air, 2026-11-29)

- The process that saves sightings was force-quit 25 times at random moments (seed 0). Crashes left 5 files without a row and 3 rollback journals. Every restart cleaned them up, and all 518 sightings had a readable picture.
- The whole system over TLS on loopback, with the real detector and the untrained package. A script taught one SOP training chair, because teaching is task 304. The name showed on the third picture, and 6 pictures saved 1 sighting. The answer and the snapshot survived a restart. This is **not** an accuracy result, because the chair was shown its own teaching picture.
