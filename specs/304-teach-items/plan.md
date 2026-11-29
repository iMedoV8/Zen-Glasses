# Implementation Plan: Teach a new item

**Branch**: `task/304-teach-items` | **Date**: 2026-11-29 | **Spec**: [spec.md](spec.md)

## In short

```text
POST /api/enrolments → collecting ── each processed picture ──────────────────────────┐
                                      detector also looks for the new kind            │
                                      same track? only one possible box? big, sharp?  │
                                      → JPEG → read back → fingerprint for each model │
10 close-ups ◄────────────────────────────────────────────────────────────────────────┘
   → saving (memory thread): files + entity + example rows, all or nothing
   → add to every gallery in one step → learned
start: rows with this model key → gallery · missing → make them from the close-ups → save → gallery
```

## Decisions

- **The object is fixed by its track**, not by what it looks like, so nothing about the new item has to be known first. A picture with more than one possible box is skipped, because a swapped track would teach a lookalike.
- **Fingerprints are made in the picture thread** as the close-ups arrive. This avoids using the Apple GPU from two threads and a long pause at the end. The database and files are written in memory's own thread. Unlike a sighting, this save must never be skipped because another save is running.
- **Model key, not model name:** a new `zen-ft` keeps its name but makes different fingerprints.
- **Old fingerprints:** after new ones are saved for a model name, rows with that name and an older key are deleted in the same transaction. If that model is not loaded, its rows stay.
- **Close-ups are JPEGs,** read back before making fingerprints. Otherwise the first fingerprint and a later one would come from slightly different pictures.
- **No check for near-identical pictures.** The requirement does not ask for it. The README tells the wearer to turn the item slowly. If tests on a real phone show that more variety is needed, it becomes its own task.

## Constitution Check

- Tests first, with fake models, fake clocks, events and temporary folders. No new dependency.
- Privacy: Decision 20 (close-ups kept until forgotten), "strangers stay unknown" and "store little" as changed by it, and "nothing personal in git" (`data/` is ignored). `RULES.md` asks for a second review of enrolment changes. **The team lead decided on 2026-11-29 to continue without the team's review.** The pull request says so and does not claim a review.
- Experiments: none. Speed: teaching in about 10 pictures. The longest wait for an answer while teaching is measured.
