# Tasks: The recognition pipeline

Tests come before the code they check; each is shown failing first.

- [x] T001 Tests, then `perception/gallery.py` (FR-001).
- [x] T002 Tests, then `perception/tracker.py`: IoU, one-to-one matching, lost tracks, IDs never reused, 3-in-a-row, a gap breaks the run (FR-003).
- [x] T003 Tests, then `perception/matcher.py`: tiny real package loads; wrong sha256 and wrong `trained_by` for the slot are refused (FR-002).
- [x] T004 Tests, then `perception/pipeline.py`: scenarios 1–4, only the taught kinds, no items → detector not run, separate galleries (FR-004).
- [x] T005 Tests, then `perception/detect.py`: missing or changed weights stop before ultralytics is imported; a missing CLIP file is never downloaded by the brain (FR-005).
- [x] T006 Tests, then picture checks: broken JPEG, more than 12 megapixels refused before decoding (scenario 7).
- [x] T007 Tests, then `api/`: worker thread, busy → dropped, health answers while a picture is processed, missing models, `PUT /api/settings/object-model`, `GET /api/models`, `metrics` (FR-006).
- [x] T008 Tests, then the `detections: real | fake` setting (FR-007).
- [x] T009 Test: the brain imports no training folder, checked in a fresh process (FR-008).
- [x] T010 Documents: `docs/system.md` (the two routes' shapes, the 12-megapixel limit, fake mode) and the README section "Starting the brain" (where the weights and packages go, fake mode for page work).
- [x] T011 Gate: `make check`, `make smoke`, `make security`.
