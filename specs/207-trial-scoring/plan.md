# Implementation Plan: Trial kits

**Branch**: `task/207-trial-scoring` | **Date**: 2026-11-29 | **Spec**: [spec.md](spec.md)

## In short

```text
configs/trials.yaml ── new ──► trials/<trial>.csv (blank, numbered, ignored by git)
                                     │ the team fills them in
                                     ▼
                    score: check EVERY sheet first → then replace results/trials/summary.csv
```

`src/zen_glasses/evaluate/trials.py` holds both commands. No new dependency.

## Decisions

- **The trials are a config, not code.** Planned tries are written down and committed before the trials, so the git history shows any later change.
- **Filled sheets stay out of git.** The plan's example read them from `results/trials/`. They can hold names or what someone did, so only the scores go into `results/`. The sha256 links each score to its sheet. The team keeps the sheets on the team's private drive, as it does with the recordings.
- **Missing sheets:** trials that have not started are listed as "not started" and have no summary rows. If a trial was scored before and its sheet is now missing, scoring stops, so scores cannot quietly disappear.
- **Both judges must agree** (`ask`). This is the cautious choice and is easy to explain.
- **`person_reminder` split:** 20 enrolled and 10 stranger tries, chosen by the team lead on 2026-11-29, before any try (15 and 15 was recommended). Even with no false triggers in 10 tries, the 95% interval is 0% to 28%, so the report says "0 of 10", not "never".

## Constitution Check

- Tests first. Honest experiments: planned tries are fixed, incomplete sheets are marked, and nothing is left out.
- Privacy: filled sheets are ignored by git, and typed text never reaches the summary or a message. The second-review rule (faces, forget, cloud) does not apply.
- Speed targets: none. (The `speed` sheet records measurements that people make later.)
