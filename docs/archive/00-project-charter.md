# 00 — Project charter: goals, scope and success

> **In short.** This is the project's starting agreement: why we build Zen Glasses, what is in and out of scope, what counts as success, and our limits (time, people, money, privacy). A **charter** is the one document everyone signs off before work starts.
>
> **Who reads it:** Everyone, once; the instructor or TA if they want the big picture.

| Field | Value |
|---|---|
| Project | Zen Glasses |
| Course | CS366 Introduction to Artificial Intelligence — course project "Applications of Machine Learning in Solving Real-world Problems" |
| Document | Project charter |
| Basis | PMBOK® Guide project charter elements, tailored for a three-person course project |
| Version | 1.0 (draft for the team lead's review) |
| Date | 2026-11-23 |
| Authors | Member 1 · Member 2 · Member 3 |
| Approved design | [`design.md`](../design.md) |

## 1. Purpose of this charter

This charter authorises the project, states why it exists, what it must deliver and how success is judged. Every later document (requirements, architecture, plans) traces back to the objectives here. If a later document contradicts this charter, work stops and the team lead decides.

## 2. Problem statement

People lose everyday items and mix up belongings that look almost the same: identical water bottles, chargers, keys, medicine boxes. Generic vision models can say "a bottle", not "**your** bottle". People also forget small intentions tied to things and people ("pack the charger", "ask Dr. X about the deadline").

Zen Glasses is a pair of smart glasses (a phone inside an openable VR box, styled like Apple Vision) that:

1. recognises **your exact item** among near-identical lookalikes, using a model the team trains;
2. remembers where items and people were last seen;
3. learns new items and people on the spot, without retraining;
4. shows and speaks reminders when you look at the item or person they are tied to;
5. answers spoken questions ("where are my keys?", "did I take my medicine?").

## 3. Business case (course case)

| Driver | How Zen Glasses answers it |
|---|---|
| Course grading: problem selection (10%) | A real, everyday problem with an assistive angle (memory support) |
| Data acquisition and preprocessing (20%) | Public, documented benchmark (Stanford Online Products) plus our own released dataset and real preprocessing work |
| Model building (40%) | A nine-rung **training ladder** comparing training techniques, with tuning and cross-validation |
| Evaluation (20%) | Three test sets (unseen classes, unseen room, head-mounted camera) plus system trials |
| Documentation (10%) | This documentation set, the report and the release of a documented dataset |
| Instructor preference | The instructor rewards **training and training techniques**; the ladder is the core |
| Best-project vote | A live headset demo: the TA's own bottle lights up among four lookalikes |

## 4. Objectives (SMART)

| Objective | What it means | Measure of success | Due (course week) |
|---|---|---|---|
| Proposal | Submit the project proposal | `proposal.md` accepted by the instructor | Week 3 |
| Data ready | Acquire and preprocess all datasets | Preprocessing statistics, sample crops and the datasheets exist; splits pass the leakage test | Week 6 |
| Training ladder done | Build and tune the training ladder (rungs 0–8) | One results row per rung on all three test sets; each rung has a config and seeds | Week 11 |
| Evaluation done | Evaluate models and system features | Evaluation tables of [`17-experiment-and-evaluation-protocol.md`](17-experiment-and-evaluation-protocol.md) filled with measured numbers | Week 12 |
| Report and demo | Deliver the final report and demo | Report submitted; the demo runs twice in a row with the headset on | Week 13 |
| Training beats lookalikes | Show that training helps on lookalikes | Fine-tuned model beats the frozen pretrained baseline on lookalike Recall@1 on the unseen test session (target, not measured) | Week 11 |

## 5. Scope

### 5.1 In scope

- Training ladder for instance-level recognition (deep metric learning) on Stanford Online Products and our "Zen Lookalikes" recordings.
- Features: Which one is mine?, Where did I leave it?, Teach it a new item, Object reminders, People (naming, who did I see, people reminders), Voice assistant, Did I do it today?, Forget, Video search.
- Headset view (`/headset`) on a phone in a VR box and an audience view (`/audience`) on the projector.
- Laptop "brain": FastAPI backend, SQLite memory, perception models.
- Evaluation of every trained and pretrained component.
- Release of the Zen Lookalikes dataset with a datasheet.

### 5.2 Out of scope

- Hand tracking and the "packed into bag" rule (cut in the approved design).
- Training our own face, speech or language models (pretrained models are used and labelled as such).
- Continuous cloud streaming, and sending audio, faces or memory data to the cloud (cloud models are used only on request, [Decision 13 (cloud only on request)](adr/0013-hybrid-cloud-on-request.md)).
- Native mobile apps, app stores, multi-user accounts, sync between devices.
- Commercial launch, trademark registration, production hardware.

### 5.3 Anti-goals (failure even if it "works")

- A polished headset demo with a thin, untested training ladder.
- Numbers that cannot be repeated, or test data that leaked into training or tuning.
- Recognising or storing anyone who did not agree to it.

## 6. High-level requirements

The full requirements are in [`04-software-requirements-specification.md`](04-software-requirements-specification.md) and [`05-non-functional-requirements.md`](05-non-functional-requirements.md). At charter level:

1. The trained model must separate lookalike items better than a frozen pretrained model.
2. The live loop and every trained feature run on one laptop and one phone on the same Wi-Fi; cloud models are used only on request (command text, or one face-blurred frame for "ask about what I see"), and everything trained still works without internet.
3. Every reported result is repeatable from a config file, seeds and a commit.
4. Only consenting people are enrolled; "forget" removes everything about them.

## 7. Deliverables

| Deliverable | Form |
|---|---|
| Project proposal | `docs/proposal.md` (and PDF/Word for submission) |
| Pre-code documentation set | `docs/00-…28-…`, decision records, OpenAPI file, datasheets |
| Datasets | Preprocessed SOP splits (not committed); Zen Lookalikes released with a datasheet |
| Trained models | Weights per ladder rung (stored outside git) and model cards |
| Software | Python package `zen_glasses`, FastAPI backend, Next.js screens, Streamlit lab app |
| Results | `results/*.csv`, figures, the "watch it learn" animation |
| Headset | Phone-in-VR-box hardware with camera opening |
| Final report and presentation | Report mapped to the grading criteria; live demo with backup video |

## 8. Milestones

| Milestone | Course week | Exit criterion |
|---|---|---|
| M1 Proposal submitted | 3 | Proposal accepted |
| M2 Documentation baseline | 3–4 | This documentation set reviewed and merged |
| M3 Data ready | 6 | objective "Data ready" met |
| M4 Ladder complete | 11 | objective "Training ladder done" met |
| M5 Evaluation complete | 12 | objective "Evaluation done" met |
| M6 Final report and demo | 13 | objective "Report and demo" met |

The detailed schedule is in [`21-project-management-plan.md`](21-project-management-plan.md).

## 9. Stakeholders

| Stakeholder | Interest | Influence |
|---|---|---|
| Instructor | Grades the project; values training techniques | High |
| Teaching assistants | Assess milestones; take part in the demo | Medium |
| Team lead (Member 1) | Owns decisions, the ML ladder and evaluation | High |
| Member 2 | Perception, backend, memory, voice | High |
| Member 3 | Screens, headset hardware, report | High |
| Classmates | Audience; possible best-project voters | Low |
| People filmed or enrolled | Privacy and consent | High (veto over their data) |

Details: [`02-stakeholders-personas-journeys.md`](02-stakeholders-personas-journeys.md).

## 10. Roles and authority

| Role | Person | Authority |
|---|---|---|
| Team lead / product owner | Member 1 | Approves specs, plans, merges to `main`, scope changes |
| ML lead | Member 1 | Training ladder, experiments, evaluation |
| Perception and backend lead | Member 2 | Detector, faces, memory, reminders, voice, API |
| Frontend, headset and report lead | Member 3 | Headset and audience screens, hardware, report and slides |
| Orchestrating coding agent | Claude Code | Plans and writes code under spec-kit; never merges |

Who does what in each area: [`21-project-management-plan.md`](21-project-management-plan.md).

## 11. Constraints

- Three students with mixed coding and ML experience.
- Course milestone dates (weeks 3, 6, 11, 12, 13).
- Hardware: the team's laptops and phones; one VR box; no paid GPU budget assumed.
- Budget: a small pay-per-use cloud API cost for the assistant features, capped at the provider (amount set by the team lead; no price assumed here).
- The dataset must be public and well documented (course rule).
- Privacy: faces and voice processed locally; cloud only on request with faces blurred; consent for every enrolled person.

## 12. Assumptions

- The phone browser allows camera access over HTTPS on the local network.
- Stanford Online Products and LFW may be used for course research under their terms (to verify, see [`16-data-management-plan.md`](16-data-management-plan.md)).
- Free or existing compute is enough to train each rung within the budget in [`15-ml-system-design.md`](15-ml-system-design.md) (to verify by measurement).

## 13. Summary of risks

Top risks (full register: [`22-risk-register.md`](22-risk-register.md)): training compute too slow; lookalike data too small or too easy; phone streaming lag; voice misfires in a noisy room; scope creep from features and polish starving the ladder.

## 14. Budget

No money is budgeted. Costs avoided by design: local models only, free tooling, existing devices. Any purchase (power bank, head strap) is the team lead's decision.

## 15. Approval

| Role | Name | Decision | Date |
|---|---|---|---|
| Team lead | Member 1 | Pending | — |
| Member 2 | Member 2 | Pending | — |
| Member 3 | Member 3 | Pending | — |
