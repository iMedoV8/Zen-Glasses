# 02 — Stakeholders, Personas and User Journeys

## 1. Stakeholder register

| ID | Stakeholder | Role | Interests and concerns | Influence | Interest | Engagement |
|---|---|---|---|---|---|---|
| SH-1 | Instructor | Grades the project | Real problem, public data, depth of training techniques, sound evaluation, clear report | High | High | Milestone submissions; ask early about self-recorded data and the RL/ML scope |
| SH-2 | Teaching assistants | Review milestones, attend demo | A demo they can follow; honest results | Medium | Medium | Demo rehearsal invitation; audience view shows the AI's reasoning |
| SH-3 | Team lead (Member 1) | Product owner, ML lead | Ladder quality, deadlines, grade | High | High | Owns every decision; approves specs and merges |
| SH-4 | Member 2 | Perception and backend | Clear interfaces, stable models | High | High | Weekly sync; owns FR-FAC, FR-MEM, FR-REM, FR-VOI |
| SH-5 | Member 3 | Screens, headset, report | Approved stills, working stream, report structure | High | High | Weekly sync; owns FR-UI, the report |
| SH-6 | Enrolled people (teammates, TA volunteers) | Data subjects | Consent, deletion, no misuse of their face | High (veto) | Medium | Consent form; "forget" demonstrated |
| SH-7 | Bystanders | Appear in camera view | Not being identified or stored | Medium | Low | Unknown faces never named or stored |
| SH-8 | Classmates | Audience, best-project voters | A memorable, understandable demo | Low | Medium | Presentation |
| SH-9 | Dataset authors (SOP, LFW) | Licence holders | Correct citation, research-only use | Low | Low | Cite and follow terms |
| SH-10 | Future users (assistive angle) | People with memory difficulties | Reliability, no false reassurance | Low (today) | — | Honest "last seen" wording; report's future work |

### Power–interest grid

```mermaid
quadrantChart
    title Stakeholder power and interest
    x-axis Low interest --> High interest
    y-axis Low power --> High power
    quadrant-1 Manage closely
    quadrant-2 Keep satisfied
    quadrant-3 Monitor
    quadrant-4 Keep informed
    Instructor: [0.9, 0.95]
    Team lead: [0.95, 0.9]
    Member 2: [0.85, 0.75]
    Member 3: [0.85, 0.72]
    Enrolled people: [0.55, 0.8]
    TAs: [0.6, 0.55]
    Bystanders: [0.2, 0.45]
    Classmates: [0.6, 0.2]
    Dataset authors: [0.15, 0.25]
```

## 2. Personas

Personas are illustrative, not real people. They guide priorities and acceptance criteria.

### P1 — Sara, the busy student (primary wearer)

- 21, shares a flat with three people who own the same steel water bottle and the same white chargers.
- Loses keys weekly; forgets to pack her charger before labs.
- **Goals:** know which bottle is hers; find her keys fast; be reminded at the right moment, not at a fixed time.
- **Frustrations:** phone reminders fire at the wrong time; "Find My" needs a tag on everything.
- **Needs from Zen Glasses:** lookalike recognition, "where did I leave it?", object reminders.
- **Success looks like:** "I looked at the shelf and it told me that one is mine."

### P2 — Omar, the teaching assistant (demo participant)

- Runs labs, sees many demos, has 5 minutes per team.
- **Goals:** understand quickly what is trained and what is ready-made; see it fail honestly.
- **Needs:** the audience view with confidence scores and the trained/untrained switch; a clear honesty slide.
- **Success looks like:** "I picked my bottle, and only the trained model got it right."

### P3 — Huda, the grandmother (assistive future user)

- 72, mild memory difficulties, takes daily medicine.
- **Goals:** know whether she already took her medicine; know who visited.
- **Frustrations:** forgetting whether a task is done; embarrassment about forgetting names.
- **Needs:** "did I do it today?", "who did I see?", spoken answers, large text.
- **Constraints:** must never be falsely reassured; answers must say "last seen" and show the snapshot.
- Used for future-work discussion and safety wording; not a demo user.

### P4 — Dr. Khaled, the instructor (grader)

- Values training techniques, sound evaluation and reproducibility.
- **Needs:** a ladder table with confidence intervals, an ablation story, clear separation of trained and pretrained parts, honest failure analysis.
- **Success looks like:** "Each technique has a measured gain, and the test set was never touched for tuning."

## 3. User journeys

### J1 — Sara: "Which bottle is mine?"

| Stage | Action | Zen Glasses | Emotion | Requirements |
|---|---|---|---|---|
| Trigger | Four lookalike bottles on the kitchen counter | — | Unsure | — |
| Look | Looks at the counter wearing the glasses | Detects four bottles, matches each to the gallery | Curious | FR-REC-001…004 |
| Result | Sees one glass card "Sara's bottle" | Only the confident match gets a card; others get none | Relieved | FR-REC-003, FR-UI-003 |
| Doubt | Holds a bottle at an odd angle | Card says "not sure" when below threshold | Trusts it | FR-REC-005 |

### J2 — Sara: "Where are my keys?"

| Stage | Action | Zen Glasses | Emotion | Requirements |
|---|---|---|---|---|
| Earlier | Walks past the shelf in the morning | Logs a sighting of the keys with a snapshot | — (unaware) | FR-MEM-001…003 |
| Need | Late for class; says "where are my keys?" | Speech → command → last sighting | Stressed | FR-VOI-001…004, FR-MEM-004 |
| Answer | Hears "Last seen on the shelf at 08:12" and sees the snapshot | Says "last seen", never "they are there" | Relieved | FR-MEM-005 |
| Act | Finds the keys | — | Happy | — |

### J3 — Sara: "Pack the charger"

| Stage | Action | Zen Glasses | Requirements |
|---|---|---|---|
| Set | Types or says "remind me to pack the charger when I see my bag" | Creates a reminder tied to the bag | FR-REM-001, FR-VOI-003 |
| Trigger | Looks at her bag the next morning | Bag recognised for ~1 s → glass card and speech | FR-REM-003…005 |
| Close | Reminder marked delivered; visible in the memory view | | FR-REM-006 |

### J4 — Omar: the demo

| Stage | Action | Zen Glasses | Requirements |
|---|---|---|---|
| Meet | A teammate wearing the glasses says "this is Omar" (with consent) | Enrols Omar's face from ~10 frames | FR-FAC-001…003 |
| Remind | "Remind me to ask Omar about the deadline" | People reminder created | FR-REM-002 |
| Return | Omar leaves and comes back | Reminder pops up and is read aloud | FR-REM-004 |
| Switch | Presenter flips to the untrained model | Wrong bottle gets the card | FR-UI-007 |
| Forget | "Forget Omar" + confirmation | Name disappears; data deleted | FR-FGT-001…004 |

### J5 — Huda: "Did I take my medicine?" (future use)

| Stage | Action | Zen Glasses | Requirements |
|---|---|---|---|
| Morning | Holds the medicine box close while reading it | Up-close event logged (≥ 2 s) | FR-DID-001 |
| Later | Asks "did I take my medicine today?" | Finds today's up-close event | FR-DID-002 |
| Answer | "I saw the medicine held up close at 08:14" + snapshot; never "you took it" | Honest wording | FR-DID-003 |

### J6 — Dr. Khaled: reading the results

| Stage | Action | Evidence |
|---|---|---|
| Reads report chapter on the ladder | Table: rung → Recall@1/5, MAP@R with 95% CI on three test sets | [`17-experiment-and-evaluation-protocol.md`](17-experiment-and-evaluation-protocol.md) |
| Checks honesty | Splits, leakage test, configs and seeds | NFR-REPRO-001…005 |
| Watches it learn | Embedding animation from epoch 0 to final | FR-ML-012 |
