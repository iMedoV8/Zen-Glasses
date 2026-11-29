# Implementation Plan: Run record fixes from the rung 3 review

**Branch**: `task/116-run-record-fixes` | **Date**: 2026-11-29 | **Spec**: [spec.md](spec.md)

## In short

One Git attributes file, one new metadata field set where the runner already picks the precision (`src/zen_glasses/train/runner.py`, next to `autocast_context`), one error message in `src/zen_glasses/data/splits.py`, and document edits. No dependency, config or score changes.

## Constitution Check

- Tests first: a test that the committed split files contain no CR byte, and a test that a fake CPU run asking for bf16 records `precision_used: float32`. The Windows path message has no failing case on macOS; the existing test `test_split_file_names_the_missing_picture` (unchanged) is the Windows check, as the Legion run showed.
- Privacy: none touched. Experiments: repeatable runs (more honest run records; split hashes stable across systems). Speed: none.

## Risks

- `.gitattributes` could renormalise files already committed with CRLF: none are (checked with `git ls-files --eol`).
- Old runs (rungs 1–3) have no `precision_used`; their rows already say what they used.
