# Feature Specification: The recognition pipeline

**Feature Branch**: `task/302-recognition` · **Feature folder**: `specs/302-recognition` · **Created**: 2026-11-29 · **Status**: Done

**Input**: Phase 3.3, task 302: "The recognition pipeline in `src/zen_glasses/perception/` following `docs/system.md`: the YOLO-World detector wrapper; the object matcher, which loads a model package from `artifacts/`, checks its sha256 and uses its threshold; the gallery; the IoU tracker with steady labels; "not sure" below the threshold; lookalike exclusivity within a frame; and the switch `PUT /api/settings/object-model` between trained and untrained. Requirements: `mine-find-objects`, `mine-name-only-if-sure`, `mine-model-switch`, `screen-audience-mirror`. Never block the live view: drop frames when busy. Replace the fake detections from task 301. Tests use a fake detector and a fake embedder."

## In short

Real pictures go in; boxes with a name, or "not sure", come out. YOLO-World (pretrained) finds things of the taught kinds, the active object model turns each into a fingerprint, and the gallery says whose item it is. A name shows only when it is sure, 3 frames in a row. The presenter can switch between our trained model and the untrained one while it runs.

## User Scenarios & Testing *(mandatory)*

1. **Name.** **Given** a taught item in view whose match is at or above the threshold, **When** the same match holds for 3 frames in a row, **Then** frames 1–2 say `unsure` (no name) and frame 3 says `confirmed` with the name. One different or unsure frame starts the count again.
2. **Not sure.** **Given** the best match is below the threshold, **Then** the object is `unsure` with `entity_id` and `label` null.
3. **Lookalikes.** **Given** two objects in one frame that both match the same item, **Then** only the better match can get the name; the other is `unsure`.
4. **Switch.** **Given** both models are loaded, **When** a paired page sends `PUT /api/settings/object-model`, **Then** the next picture uses the other model with its own examples and threshold, in under 1 second, and every name must be earned again (3 frames). If that model is not loaded, the answer is `MODEL_NOT_READY` and the current model stays active.
5. **Busy.** **Given** a picture is being processed, **When** another arrives on the same connection, **Then** it is dropped with an `error`, never queued, and the server keeps answering other requests (for example `/api/health`).
6. **Missing models.** **Given** no packages or detector weights, **Then** the brain still starts, `/api/health` says what is missing, and a picture gets `MODEL_NOT_READY`. It never downloads anything, and never calls the untrained model "trained".
7. **Hostile picture.** A broken JPEG gets `UNSUPPORTED_MEDIA`; one that declares more than 12 megapixels is refused from its header with `FILE_TOO_LARGE`, before its pixels are decoded. The connection stays usable.

## Requirements *(mandatory)*

| Requirement | Defined in | Shown to be met by |
|---|---|---|
| `mine-find-objects`, `mine-name-only-if-sure`, `mine-model-switch` | [docs/requirements.md](../../docs/requirements.md) | Tests with a fake detector and fake embedders |
| `screen-audience-mirror` (the brain's part) | [docs/requirements.md](../../docs/requirements.md) | `metrics` messages and `GET /api/models` name the active model and who trained it |
| `security-upload-checks` | [docs/requirements.md](../../docs/requirements.md) | Tests: weights checksum before loading; picture size checked before decoding |

- **FR-001 Gallery** (`perception/gallery.py`): add, remove and best match by cosine similarity; an item scores its best saved example. One gallery per model: fingerprints from different models are never mixed. Wrong shapes or non-finite numbers are refused.
- **FR-002 Object model** (`perception/matcher.py`): embedder, gallery, threshold, name and `trained_by`, loaded with `models/package.py::load_package` (which checks the sha256). The "trained" slot accepts only `trained_by: "us"`, the "untrained" slot only `trained_by: "pretrained"`. A `gallery.npz` inside a package is not loaded: its labels are dataset IDs, not the wearer's items.
- **FR-003 Tracker** (`perception/tracker.py`): matches boxes between frames by IoU (at least 0.3, one to one, best overlap first), keeps an unseen track for a few frames, never reuses a track ID, and needs the same name 3 frames in a row. A frame where the track is not seen breaks the run.
- **FR-004 Pipeline** (`perception/pipeline.py`): `process(frame) -> FrameResult` and `set_object_model(name)` as in [system §2](../../docs/system.md#2-code-folders), plus `add_item` (used by tests and task 304), which saves examples in every loaded model's gallery. The detector looks only for the kinds of the taught items; with none taught it is not run. A match counts only for an item of the detected kind. Lookalike exclusivity is decided before the steady-label step. No database, no HTTP.
- **FR-005 Detector** (`perception/detect.py`): before ultralytics opens `weights/yolov8s-worldv2.pt`, check that it exists and that its sha256 is the one GitHub publishes for the official release (v8.4.0): `9b2c17ab6124a913e9b3a5c170617920d91b0f01111a8479da69f00e2cf27792`. Missing or different: stop with a message; never let the library download it.
- **FR-006 API**: pictures are decoded and processed in a worker thread, one at a time. `PUT /api/settings/object-model` with `{"object_model": "trained" | "untrained"}` returns the same shape. `GET /api/models` lists each model's name, who trained it, where it runs and its threshold. Audience pages get `metrics` about once a second. Both routes need the token.
- **FR-007 Fake mode**: the fake detections from task 301 stay only for building the pages without models, behind the setting `detections: fake` (`ZEN_DETECTIONS=fake`). The default is `real`, and `/api/health` says which is in use.
- **FR-008**: The brain never imports `data`, `train`, `evaluate` or `export`. A test checks this in a fresh Python process.

## Success Criteria *(mandatory)*

- **SC-001** Tests cover every scenario with no real weights and no network.
- **SC-002** `make check`, `make smoke`, `make security` pass.
- **SC-003** The frames-per-second baseline (`results/speed.csv`, target 4 or more) is **not measured in this task** until real packages and weights are on the laptop. It must not be invented.

## Out of scope

Saving items and the database (303), teaching on the phone (304), faces (307), sightings and reminders (303, 305).
