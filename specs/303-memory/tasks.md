# Tasks: Memory

Tests come before the code they check; each is shown failing first.

- [x] T001 Tests, then `memory/database.py`: fresh start, running it twice, a migration that fails halfway changes nothing, newer and damaged databases refused and left unchanged byte for byte, foreign keys and `secure_delete` on, folder mode 700 (FR-001, scenario 7).
- [x] T002 Tests, then entities in `memory/store.py`: name limits, uniqueness whatever the capitals ("Émile" and "émile"), hostile names stored as plain text (FR-002, FR-003).
- [x] T003 Tests, then `memory/snapshots.py`: size, never enlarged, no metadata, random name, no temporary file left after a failure (FR-004).
- [x] T004 Tests, then saving a sighting: all or nothing (the file fails; the insert fails), the 10-second rule, clock set back, after a restart, two threads at once (scenarios 1 and 5, FR-005).
- [x] T005 Tests, then retention and clean-up: just under and over 7 days, a failed file delete is retried at the next start, files without rows removed, links and files with other names untouched (scenarios 5 and 6).
- [x] T006 Tests, then last-seen wording: today, another day, around local midnight, with and without other things, never seen, no "is there" (scenario 2).
- [x] T007 Tests, then the routes: token, filters, limits, time zones, unknown IDs, snapshot path tricks, no row → 404, `no-store`, 503 without a database (FR-006, FR-008).
- [x] T008 Tests, then saving from the live view: detections arrive while a save is held up, saves are skipped while one runs, a failed save keeps the live view going and logs only its kind, "not sure" never saves, sessions (scenario 4, FR-007, FR-009).
- [x] T009 Tests, then start-up: the real mode opens the database, fake mode does not, `/api/health`; `data_dir` in `configs/app.yaml`.
- [x] T010 Test: 10,000 sightings, each answer under 200 ms (SC-002).
- [x] T011 Documents: `docs/system.md` (§3.1 answer shapes and `limit`, §4 what exists now).
- [x] T012 Gate: `make check`, `make smoke`, `make security`.
