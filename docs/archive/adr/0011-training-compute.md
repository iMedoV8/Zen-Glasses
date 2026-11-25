# Decision 11: Where the training ladder runs

- Status: Proposed (decide after quick test "Training time")
- Date: 2026-11-23
- Deciders: Team lead

## Context
The ladder has nine rungs, hyperparameter searches and repeated seeds. Feasibility estimates 15–40 minutes per SOP epoch on an Apple Silicon laptop (not measured). Privacy rules forbid sending faces or voice anywhere; the training data (SOP and object-only Zen Lookalikes) contains no people.

## Options
1. **Team laptops (PyTorch MPS):** private, free, slowest.
2. **Free cloud GPU notebook (e.g. Kaggle or Colab):** faster, quotas and session limits; only public SOP and object-only recordings uploaded.
3. **University lab GPU:** fast if available; needs access.

## Proposed decision
Measure in quick test "Training time". Prefer option 3 if available, otherwise option 2 for SOP rungs and option 1 for stage 2 and final checks. Never upload faces, voice or headset clips with people.

## Consequences
- Run metadata records the device, so numbers stay comparable (`repeat-run-records`).
- Exported artefacts are copied to the demo laptop; checksums recorded.
