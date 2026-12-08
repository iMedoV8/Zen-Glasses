# Datasheet: Zen Lookalikes (not recorded)

> **Not recorded.** [Decision 24](../design.md#decisions) (6 December 2026) replaced Zen Lookalikes with public data (CORe50 and PODS). This page is kept only as a record of the plan; nothing below was collected.

> **In short.** The standard description of our own lookalike dataset (why we made it, what is in it, how it was collected and may be used), following "Datasheets for Datasets" (Gebru et al.). It is published together with the dataset. The data worker fills in the parts marked *to fill*.

## Motivation
- **Why:** public product datasets have few near-identical *instances* owned by the same people; we need lookalike groups recorded in realistic rooms to test "which one is mine?".
- **Who:** the Zen Glasses team (CS366 course project). **Funding:** none.

## Composition
- Instances: everyday items owned by the team, in lookalike groups (target ≥ 4 groups × 3–4 items) plus distinct items.
- Each instance: video clips (10–20 s) in 4 recording sessions (rooms/lighting), and the extracted crops.
- Labels: item ID, group ID, session ID, clip ID (from folder structure).
- **No people, faces or voices.** Hands may appear holding items.
- Counts: *to fill* (per item, per session, per split).

## Collection process
- Recorded with phone rear cameras (model *to fill*), 1080p 30 fps, audio stripped.
- Protocol: in the git history of training and data §4 (removed by Decision 24). Dates *to fill*.
- Recorded by team members; item owners agreed to publication.

## Preprocessing
Frames at 5 fps → YOLO-World crop → blur filter → perceptual-hash dedup → session splits. Removal counts in the preprocessing report. Raw clips kept.

## Uses
- Intended: instance-level retrieval, lookalike discrimination, domain-shift studies.
- Not intended: anything about people (there are none).
- Known limitations: few groups, one city, team's own items, phone camera bias.

## Distribution
- Planned: Hugging Face or Kaggle, licence CC BY 4.0 (team lead to confirm), after the release checklist in the data plan.

## Maintenance
Contact: team lead. Versioned (`v1`); errata in the dataset card.
