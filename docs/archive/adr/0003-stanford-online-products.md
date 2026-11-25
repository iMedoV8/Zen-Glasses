# Decision 3: Stanford Online Products as the public training set

- Status: Accepted
- Date: 2026-11-23
- Deciders: Team lead

## Context
The course requires a public, well-documented dataset. The task is instance-level retrieval of everyday objects, including on classes never seen in training.

## Decision
Train on Stanford Online Products (Song et al., 2016): 120,053 images of 22,634 products in 12 categories, with an official class-disjoint split (59,551 train / 60,502 test images). Our own Zen Lookalikes recordings are used for stage-2 training and as a real-world test, and are released with a datasheet.

## Consequences
- Standard benchmark: results can be compared with published metric-learning numbers using the Musgrave et al. (2020) protocol.
- Test classes are unseen, which directly tests few-shot enrolment.
- SOP images are clean product photos; the gap to headset footage is measured explicitly (rung 7, headset test set).
- Licence terms must be read and cited ([`16-data-management-plan.md`](../16-data-management-plan.md)).

## Alternatives considered
- **Only self-recorded data:** violates the course rule.
- **Products-10K:** larger, retail-focused; heavier download.
- **CUB-200 / Cars196:** fine-grained but not everyday objects.
