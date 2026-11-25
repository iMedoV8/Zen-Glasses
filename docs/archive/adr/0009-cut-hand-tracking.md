# Decision 9: Cut hand tracking; "up close for 2 s" rule instead

- Status: Accepted
- Date: 2026-11-23
- Deciders: Team lead (approved design)

## Context
The original plan detected "held" and "packed" actions with MediaPipe hand tracking and bag-overlap rules. These rules are fragile, produce false positives and are not trained by the team.

## Decision
Remove hand tracking and the "packed" event. "Did I do it today?" uses an up-close event: a named item covers at least 15% of the frame for at least 2 seconds. Answers say the item was "seen held up close", never that the action was done.

## Consequences
- One fewer model; simpler perception loop.
- Weaker evidence than true hand detection; stated honestly in answers and the report.
- Evaluation: 30 scripted actions including glance decoys.

## Alternatives considered
- **Keep MediaPipe hands:** more convincing, more fragile and time-consuming.
- **Drop the feature:** loses the assistive story (persona P3).
