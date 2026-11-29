# Tasks: Item reminders

Tests come before the code they check; each is shown failing first.

- [ ] T001 Tests, then migration 3 (`reminder`): version 1 and 2 databases keep their rows, a failed migration changes nothing, and deleting an item deletes its reminders.
- [ ] T002 Tests, then the store: create, list, edit and delete, every rule in scenario 8, and a late delivery that cannot undo a newer change (scenarios 1, 8 and 9).
- [ ] T003 Tests, then the run's start time in the tracker and pipeline: a miss, another name, a model switch and a new connection (FR-002, scenario 2).
- [ ] T004 Tests, then the engine: just under and exactly 1 second, never before the name is confirmed, created while the item is in view, "not sure", two lookalike IDs, several reminders in order, once only (scenarios 2, 3 and 4).
- [ ] T005 Tests, then repeating: just under and exactly 5 minutes, every confirmed picture counts, no headset, pictures whose detections were not sent, coming back for less than 1 second, after a restart, never fired (scenarios 6 and 7).
- [ ] T006 Tests, then sending and saving: failed send, failed save and retry, a change while firing, a busy memory worker, a slow audience page (order, limit and no delay), shutdown (scenarios 4, 5 and 9; FR-003 and FR-004).
- [ ] T007 Tests, then the routes: token, every error, very large IDs, text rules, `no-store`, fake mode, private logs, changes used from the next picture (FR-005 and FR-006).
- [ ] T008 Documents: `docs/system.md` (§3.1 shapes, §3.2, §4 tables) and `docs/README.md` (how to add a reminder).
- [ ] T009 Gate: `make check`, `make smoke`, `make security`.
