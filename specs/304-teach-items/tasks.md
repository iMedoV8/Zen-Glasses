# Tasks: Teach a new item

Tests come before the code they check; each is shown failing first.

- [ ] T001 Tests, then migration 2 (`example`): an existing version 1 database keeps its rows, a failed migration changes nothing, and deleting an entity deletes its example rows.
- [ ] T002 Tests, then shared picture-file code for snapshots and close-ups: every snapshot test still passes unchanged, and close-ups have the same protection (FR-005).
- [ ] T003 Tests, then saving an item in the store: new item, adding to an existing one, name taken meanwhile, failure at every file, row and commit, clean-up at start, 7-day clean-up leaves close-ups alone (scenarios 4 and 6).
- [ ] T004 Tests, then the model key: changed weights, kind, image size or length each give a new key; the same package gives the same key (FR-004).
- [ ] T005 Tests, then following in the pipeline: tapped or nearest the centre, kind rules, a lookalike nearby, boxes that cross, lost object, small and blurry pictures, the new kind removed after failure (scenarios 2, 3 and 5).
- [ ] T006 Tests, then the service: states, time limits with a fake clock, no pictures, disconnect, a second request, all models, adding to every gallery in one step before `learned` (scenarios 1, 5, 6 and 8).
- [ ] T007 Tests, then start-up: restart, changed weights, a model with no fingerprints, an unreadable close-up, old keys replaced only after the new ones are saved (scenario 7).
- [ ] T008 Tests, then the routes and live messages: token, every error, answers while a save is held up, shutdown waits for a save, nothing private in logs (FR-002, FR-006).
- [ ] T009 Documents: `docs/system.md` (§3.1 shapes, §3.2 statuses, §4 tables and files) and `docs/README.md` (how to teach an item).
- [ ] T010 Gate: `make check`, `make smoke`, `make security`.
