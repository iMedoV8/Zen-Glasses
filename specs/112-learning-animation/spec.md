# Feature Specification: The "watch it learn" animation for the final model

**Feature Branch**: `task/112-learning-animation` · **Feature folder**: `specs/112-learning-animation` · **Created**: 2026-11-28 · **Status**: Draft

**Input**: Phase 1.10, task 112: "Update the "watch it learn" animation (`train-learning-animation`) to show our lookalike groups' fingerprints moving apart across the checkpoints of the final model, saved as a video and a figure for the report and the demo (objects only)."

## In short

The animation shows training working: each lookalike group's pictures start mixed together, and move apart as the model learns. The prototype's animation drew all validation pictures, coloured by item. This task focuses it on our lookalike groups, keeps every group's items apart in colour, and saves an MP4 video, a GIF, and a before/after figure for the report. Done means the animation command does this for any run that saved per-epoch snapshots, and the lab app shows the result.

**Words used here**:
- **Lookalike group**: items the config marks with the same `group` (for example four bottles).
- **Snapshot**: the fingerprints of a fixed set of validation pictures, saved after every epoch by the runner (already done since task 001).

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Lookalike groups moving apart (Priority: P1)

**Acceptance Scenarios**:

1. **Given** a run with snapshots and a config whose items have `group`s, **When** `python -m zen_glasses.train.animation --config C [--group bottles]` runs, **Then** it draws one panel per lookalike group (or only the named group) per epoch. Each item in a group has its own colour, the epoch and that epoch's validation Recall@1 are in the title, and positions move smoothly between epochs (one 2-D layout fitted once, not a new t-SNE per epoch).
2. **Given** ffmpeg is installed, **When** it runs, **Then** it writes `watch_it_learn.mp4` and `watch_it_learn.gif`, plus `watch_it_learn_figure.png` (first and last epoch side by side) in the run folder. Without ffmpeg it writes the GIF and the figure, and says the MP4 was skipped.
3. **Given** a run whose items have no groups (for example SOP), **When** it runs, **Then** it falls back to today's all-items animation and says so.

### User Story 2 - Measured separation (Priority: P2)

**Acceptance Scenarios**:

1. **Given** the snapshots, **When** the animation runs, **Then** it also writes `separation.csv`: for each epoch and group, the mean cosine similarity within items and between items of the group. The figure shows the gap growing, a number to put beside the picture.

### Edge Cases

- A group with one item has nothing to separate and is skipped with a note.
- Snapshots contain object crops' fingerprints only (no pictures are drawn), so nothing personal is in the outputs.

## Requirements *(mandatory)*

| Requirement | Defined in | Shown to be met by |
|---|---|---|
| `train-learning-animation` | [docs/requirements.md §13](../../docs/requirements.md#13-training-and-evaluation) | User Stories 1–2 |

**Build-order step**: Phase 1.10 (task 112). The report chapters (the writing part of Phase 1.10) need real results and are not in this task.

- **FR-001**: Per-group panels, a stable layout across epochs (fit one projection on all epochs' points together, then draw each epoch's points), and the outputs above.
- **FR-002**: `separation.csv` (within-item and between-item mean cosine similarity per group per epoch).
- **FR-003**: The lab app's "Watch it learn" tab shows the MP4 if present, else the GIF, and the figure.

### Gaps found

None.

## Success Criteria *(mandatory)*

- **SC-001**: On a fake run, the command writes the GIF, the figure and `separation.csv` (and the MP4 when ffmpeg is present) in tests.
- **SC-002**: `separation.csv` values are correct on a hand-made snapshot set.
