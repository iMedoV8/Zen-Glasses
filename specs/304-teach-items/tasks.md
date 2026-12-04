# Tasks: Teach a new item

Tests come before the code they check; each is shown failing first.

- [x] T001 Tests, then migration 2 (`example`): an existing version 1 database keeps its rows, a failed migration changes nothing, and deleting an entity deletes its example rows.
- [x] T002 Tests, then shared picture-file code for snapshots and close-ups: every snapshot test still passes unchanged, and close-ups have the same protection (FR-005).
- [x] T003 Tests, then saving an item in the store: new item, adding to an existing one, name taken meanwhile, failure at every file, row and commit, clean-up at start, 7-day clean-up leaves close-ups alone (scenarios 4 and 6).
- [x] T004 Tests, then the model key: changed weights, kind, image size or length each give a new key; the same package gives the same key (FR-004).
- [x] T005 Tests, then following in the pipeline: tapped or nearest the centre, kind rules, a lookalike nearby, boxes that cross, lost object, small and blurry pictures, the new kind removed after failure (scenarios 2, 3 and 5).
- [x] T006 Tests, then the service: states, time limits with a fake clock, no pictures, disconnect, a second request, all models, adding to every gallery in one step before `learned` (scenarios 1, 5, 6 and 8).
- [x] T007 Tests, then start-up: restart, changed weights, a model with no fingerprints, an unreadable close-up, old keys replaced only after the new ones are saved (scenario 7).
- [x] T008 Tests, then the routes and live messages: token, every error, answers while a save is held up, shutdown waits for a save, nothing private in logs (FR-002, FR-006).
- [x] T009 Documents: `docs/system.md` (§3.1 shapes, §3.2 statuses, §4 tables and files) and `docs/README.md` (how to teach an item).
- [x] T010 Gate: `make check`, `make smoke`, `make security`.

## Follow-up: teach well (2026-12-04)

- [ ] T011 Tests, then pause and re-find: a gap with a new track number continues after 2 matching pictures; a lookalike is never used; two possible boxes give the `two_items` hint.
- [ ] T012 Tests, then timing for items only: steady progress goes past 10 seconds and finishes; 30 seconds without a close-up fails; the 3-minute cap fails; face teaching is unchanged.
- [ ] T013 Tests, then different views and hints: an almost identical close-up is skipped with `same_view`; small and blurry give their hints; the hint is sent only when it changes.
- [ ] T014 Tests, then cancel: the phrase and the service; a late picture after cancel saves nothing.
- [ ] T015 Teaching log line with counts only; `docs/system.md` §3.2 `hint`; `docs/requirements.md` `teach-no-retraining`.
