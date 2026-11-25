# Decision 1: Deep metric learning instead of a closed-set classifier

- Status: Accepted
- Date: 2026-11-23
- Deciders: Team lead (approved design)

## Context
The glasses must tell one specific item from near-identical lookalikes and must learn new items on the spot (`mine-name-only-if-sure`, `teach-no-retraining`). A classifier with a fixed list of classes cannot add a class without retraining and does not give a meaningful "unknown" score.

## Decision
Train an embedding model with metric-learning losses so that images of the same physical item are close and lookalikes are far apart. Recognition is nearest-neighbour search against a gallery of stored embeddings with a calibrated threshold.

## Consequences
- New items are added by storing ~10 embeddings (few-shot enrolment); no retraining.
- "Not sure" falls out naturally from the similarity threshold.
- Evaluation uses retrieval metrics (Recall@K, MAP@R) on classes unseen in training.
- The training ladder can compare several losses and mining strategies, which is the core of the grade.

## Alternatives considered
- **Softmax classifier per item:** simple, but closed-set and needs retraining for each new item.
- **Off-the-shelf features only:** no training contribution; weaker on lookalikes (kept as rung 1 baseline).
