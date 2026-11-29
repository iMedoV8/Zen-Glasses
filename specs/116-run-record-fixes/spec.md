# Feature Specification: Run record fixes from the rung 3 review

**Feature Branch**: `task/116-run-record-fixes` · **Feature folder**: `specs/116-run-record-fixes` · **Created**: 2026-11-29 · **Status**: Done

**Input**: The rung 3 review (rung 3 trained on the Legion laptop, 28–29 November 2026) found five small problems. None changes a score; each makes a run record less trustworthy or a document wrong. The team lead asked for this work to go on while rung 0 trains.

## In short

1. Git on Windows turned the frozen split files' line endings into CRLF, so their sha256 no longer matched. Make Git always keep LF for `splits/` and `results/*.csv`.
2. A run asking for bf16 on a GPU without native bf16 trains in float32 and only prints that. Record the precision actually used in `metadata.json`, so the README's claim becomes true.
3. A missing-picture error names the picture with the system's path separator, so a test fails on Windows. Name it as the split file wrote it.
4. Our SOP training split has 53,655 pictures, so an epoch is 419 steps of 128, not 465 (that is the whole official training list, 59,551, before validation products are taken out). Fix the documents and the timing notebook, and the minutes worked out from it.
5. Phase 1.4 of the plan still says DINOv2-small; since task 113 (Decision 2) rungs 1–8 use DINOv3-small.

## User Scenarios & Testing *(mandatory)*

1. **Given** a Windows clone with `core.autocrlf=true`, **When** the repository is checked out, **Then** `splits/sop_v1/*.txt` keep LF endings and their sha256 matches `metadata.json` of runs on other machines.
2. **Given** a config with `mixed_precision: bf16`, **When** it trains on a CPU, an Apple GPU or a GPU without native bf16, **Then** `metadata.json` says `"precision_used": "float32"`; on an RTX 30/40 GPU it says `"bf16"`.
3. **Given** a split file naming a missing picture `chair_final/222_0.JPG`, **When** it is read on any system, **Then** the error contains `chair_final/222_0.JPG` as written.

## Requirements *(mandatory)*

| Requirement | Defined in | Shown to be met by |
|---|---|---|
| `repeat-run-records` | [docs/requirements.md](../../docs/requirements.md) | Precision used saved in `metadata.json`; split hashes stable on Windows |
| `train-ladder` | [docs/requirements.md](../../docs/requirements.md) | Step counts and backbone names in the plan match the configs |

- **FR-001**: `.gitattributes` with `splits/** text eol=lf` and `results/*.csv text eol=lf`.
- **FR-002**: The training runner writes `precision_used` (`"bf16"` or `"float32"`) into `metadata.json`. The README sentence about skipped bf16 names this field.
- **FR-003**: `read_split_file`'s missing-picture error contains the split-file line exactly as written (it may also name the folder searched).
- **FR-004**: 465 → 419 (53,655 ÷ 128) in `docs/implementation-plan.md`, `docs/quick-tests/training-time.md` (and its minutes and hours, recomputed from the measured seconds per step), and `notebooks/timing.ipynb`.
- **FR-005**: Phase 1.4 of `docs/implementation-plan.md` and the plan's forward-looking mentions say DINOv3-small (`vit_small_patch16_dinov3.lvd1689m`). `specs/104-rung3-fine-tune/spec.md` gets a one-line note that Decision 2 changed in task 113. Finished quick tests and comparisons that really used DINOv2 stay as they are.

## Success Criteria *(mandatory)*

- **SC-001**: New tests fail before the change and pass after it: split files contain no CR byte; a CPU run with `mixed_precision: bf16` records `precision_used: float32`.
- **SC-002**: `make check`, `make smoke` and `make security` pass; no existing test is changed.

## Out of scope

Per-picture validation results and confidence intervals: that is the evaluation toolkit task (Phase 2.3), and it waits for the team lead's choice of what the bootstrap resamples (products or pictures).
