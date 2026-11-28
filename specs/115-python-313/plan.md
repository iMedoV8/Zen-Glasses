# Implementation Plan: Run on Python 3.13 (Kaggle)

**Branch**: `task/115-python-313` | **Date**: 2026-11-28 | **Spec**: [spec.md](spec.md)

## In short

A version range, a re-lock, a pinned default, one CI job and one notebook check. No library code changes; the existing tests are the proof (run on 3.13 in a separate environment, `UV_PROJECT_ENVIRONMENT=<scratch>/venv313 uv run --python 3.13 pytest`).

## Constitution Check

Tests first: the existing 373 tests are run on 3.13 before merging; no test changes. Privacy, experiments, speed: none touched (no dependency added; versions unchanged for 3.12).

## Risks

- A package without 3.13 wheels: `uv lock` resolved all 97 packages for 3.13 and the install succeeded.
- The main job switching to 3.13 by accident: prevented by `.python-version`.
