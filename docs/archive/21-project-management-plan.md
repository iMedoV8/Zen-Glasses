# 21 — Project plan: what we do, when, and who does it

> **In short.** This is how the three of us get from today to the final demo in week 13: the work broken into pieces, the timeline, who owns what, and how we keep track. The training ladder is the most important path: if it slips, everything else waits or gets cut, never the ladder.
>
> **Who reads it:** everyone, at the start of each week when choosing the next tasks.

| Field | Value |
|---|---|
| Based on | ISO/IEC/IEEE 16326 (a standard outline for project plans), simplified for a three-person course project |
| Goals and scope | [Project charter](00-project-charter.md) |
| Related plans | [Risk list](22-risk-register.md) · [Quality plan](23-quality-assurance-plan.md) · [Release plan](24-configuration-and-release-plan.md) |

## 1. Overview

We deliver Zen Glasses in steps that match the course milestones (weeks 3, 6, 11, 12 and 13). The training ladder is the **critical path**: the chain of work that decides the end date, so a delay there delays everything.

The team:
- **Member 1** (team lead): ML, the training ladder and evaluation.
- **Member 2**: the laptop app ("the brain"): object and face recognition, memory, reminders, voice, cloud.
- **Member 3**: the screens, the headset, and the report.

Claude Code writes code under our supervision, through spec-kit.

## 2. How we work

We build in small pieces, and each piece goes through **spec-kit**: write what it must do (spec), answer open questions, write how it will be built (plan), list the small steps (tasks), check that they agree, then write the code with tests first. Each piece is one pull request. After every piece, the main code still runs.

Every week: plan on day one, a short check mid-week, and a demo to each other at the end.

```mermaid
flowchart LR
    B[To-do list = build order<br/>+ requirements] --> S[Spec-kit task]
    S --> I[Write tests, then code]
    I --> PR[Pull request + automatic checks]
    PR --> M[Join the main code]
    M --> R[Weekly review]
    R --> B
```

## 3. The work, piece by piece

| Area | Pieces |
|---|---|
| **Managing the project** | Charter, plans, weekly reviews; milestone hand-ins (made with the release workflow) |
| **Documents** | This documentation set; the course proposal (week 3); the final report and slides (week 13) |
| **Data** | Download and check SOP and make the splits; record Zen Lookalikes (sessions 1–3, then session 4 last, as the unseen test); the preprocessing pipeline and its report; headset clips and their labels; the voice command set; datasheets and the public release |
| **Training ladder** | Move the prototype in, set up the package and the fake-data quick test; rungs 0–2 (baselines); rungs 3–4 (fine-tuning, hard lookalikes); rung 5 (losses); rung 6 (fine-tuning styles, LoRA); rung 7 (head-camera augmentation); rung 8 (our own data); settings search, cross-checks, threshold, export |
| **Evaluation** | Evaluation scripts, error ranges, tables and charts; live trials; looking at mistakes |
| **The brain (laptop app)** | Web API, pairing code, health check; recognition pipeline (detector, our model, tracking); memory, sightings, where-is, forget, keep period; teaching new items; reminders; faces with consent and "who did I see"; voice assistant (speech, cloud language model, Ollama, backup rules) and ask about what I see; did-I rule; video search |
| **Screens and headset** | Design pictures (made with the `impeccable` design skill) and approval; headset page; audience page; memory page; building the headset |
| **Demo** | Demo script and backup video; rehearsals and the demo checks |

## 4. Timeline

Course weeks are relative. For this chart, **week 3 is assumed to start on 2026-11-30**; we adjust when the semester calendar is confirmed.

```mermaid
gantt
    title Zen Glasses timeline (week 3 assumed = 2026-11-30)
    dateFormat  YYYY-MM-DD
    axisFormat  W%W
    section Milestones
    Proposal                  :milestone, m1, 2026-12-04, 0d
    Docs approved             :milestone, m2, 2026-12-11, 0d
    Data ready (wk 6)         :milestone, m3, 2026-12-25, 0d
    Ladder done (wk 11)       :milestone, m4, 2027-01-29, 0d
    Evaluation done (wk 12)   :milestone, m5, 2027-02-05, 0d
    Report and demo (wk 13)   :milestone, m6, 2027-02-12, 0d
    section Docs and quick tests
    Documentation set         :done,   d1, 2026-11-23, 2026-12-11
    Six quick tests           :        s1, 2026-11-30, 2026-12-11
    section Data
    SOP download + splits     :        da1, 2026-12-07, 5d
    Record sessions 1-3       :        da2, 2026-12-07, 10d
    Preprocessing + report    :        da3, after da2, 6d
    Session 4 + headset clips :        da4, 2026-12-21, 5d
    section Training ladder (critical path)
    Move prototype + quick test :crit,   l0, 2026-12-07, 5d
    Rungs 0-2                 :crit,   l1, after l0, 7d
    Rungs 3-4                 :crit,   l2, after l1, 7d
    Rung 5 losses             :crit,   l3, after l2, 7d
    Rung 6 styles             :crit,   l4, after l3, 7d
    Rung 7 augmentation       :crit,   l5, after l4, 5d
    Rung 8 own data + export  :crit,   l6, after l5, 5d
    section Brain
    API + recognition         :        b1, 2026-12-14, 10d
    Memory, teach, reminders  :        b2, after b1, 10d
    Faces                     :        b3, after b2, 7d
    Voice + ask               :        b4, after b3, 7d
    Did-I + video search      :        b5, after b4, 5d
    section Screens and headset
    Design pictures + approval:        u1, 2026-12-14, 7d
    Headset + audience pages  :        u2, after u1, 14d
    Memory page               :        u3, after u2, 5d
    Build the headset         :        u4, 2027-01-11, 5d
    section Evaluation and report
    Evaluation + trials       :        e1, 2027-01-29, 7d
    Report + slides           :        r1, 2027-01-25, 18d
    Rehearsals                :        r2, 2027-02-05, 7d
```

Red bars are the critical path (the training ladder).

### 4.1 What each milestone hands in

Each hand-in is tagged in git, so every course submission matches an exact version of the code.

| Milestone | Week | What is handed in | Git tag |
|---|---|---|---|
| Proposal | 3 | The proposal | `milestone-week-3-proposal` |
| Docs approved | 3–4 | This documentation set, reviewed and merged | `milestone-docs-baseline` |
| Data ready | 6 | Datasets, splits, preprocessing report, problems we hit | `milestone-week-6-data` |
| Training ladder done | 11 | Every rung trained, settings files, why we chose the final model | `milestone-week-11-models` |
| Evaluation done | 12 | Result tables, charts, what we learned | `milestone-week-12-results` |
| Report and demo | 13 | Final report, demo, backup video | `milestone-week-13-final` |

## 5. Who does what

This is the **draft** split; the team is still agreeing on it.

How to read the table: **Leads** = makes the final call and answers for it · **Does** = does the work · **Helps** = gives input or reviews · **Kept informed** = told about progress. Claude Code writes code under supervision.

| Area | Member 1 | Member 2 | Member 3 | Claude Code |
|---|---|---|---|---|
| Managing the project | Leads, does | Helps | Helps | Kept informed |
| Documents and proposal | Leads, does | Helps | Helps | Does |
| Final report and slides | Leads | Helps | Does | Helps |
| Data | Leads, does | Helps | Helps | Does |
| Training ladder | Leads, does | Kept informed | Kept informed | Does |
| Evaluation | Leads, does | Helps | Helps | Does |
| Brain: API, recognition, memory, teaching, reminders | Leads | Does | Kept informed | Does |
| Brain: faces, voice, ask, did-I, video | Leads | Does | Kept informed | Does |
| Screens | Leads | Helps | Does | Does |
| Building the headset | Leads | Kept informed | Does | Kept informed |
| Demo | Leads | Does | Does | Helps |

## 6. How much work

Rough guesses in **person-days** (one person working one day). We redo them after the quick tests.

| Area | Guess | Owner |
|---|---|---|
| Data | 8 days | Member 1 (Member 2 helps record) |
| Training ladder | 18 days, plus computer time ([ML design §5.3](15-ml-system-design.md)) | Member 1 |
| Evaluation | 6 days | Member 1 |
| Brain | 20 days | Member 2 |
| Screens and headset | 16 days | Member 3 |
| Report and demo | 8 days | Member 3, with everyone |
| Managing the project | 3 days | Member 1 |
| **Total** | **about 79 days** | about 26 days each over about 10 weeks |

As drafted, Member 1 carries more than the others (about 35 days against 20 and 24). Moving some training work to Members 2 and 3 would even this out and means everyone can explain training in the presentation; this is still to be decided.

## 7. How we talk

| What | When | Who | Where |
|---|---|---|---|
| Weekly planning (pick the next spec-kit tasks) | Start of the week, 30 min | Everyone | Call or meeting |
| Mid-week check | Mid-week, 15 min | Everyone | Chat |
| Demo to each other | End of the week | Everyone | Meeting |
| Pull request reviews | Within 24 hours | Someone from a different area | GitHub |
| Decisions | When made | Team lead | A decision record or a GitHub issue |
| Updates to the instructor | Each milestone, and early questions (our own recorded data, ethics approval) | Team lead | Email or office hours |

## 8. Keeping on track

- One GitHub issue per task (spec-kit can create them from `tasks.md`), labelled by area and milestone.
- Each week we compare finished tasks with the plan, and keep a ladder table (rung → status, run, result).
- At each milestone we check whether we are on time. If the ladder is more than a week late, we cut features from the end of the build order (did-I first, then voice, then faces polish). A rung is never cut without a decision record.

## 9. Changing the plan

To change the scope, a requirement or a milestone hand-in: open an issue → the team lead decides → update the requirements, the traceability matrix and this plan in the same pull request → write a decision record if it changes the architecture.

## 10. Other plans

| Plan | Document |
|---|---|
| Risks | [Risk list](22-risk-register.md) |
| Quality | [Quality plan](23-quality-assurance-plan.md) |
| Versions and releases | [Release plan](24-configuration-and-release-plan.md) |
| Testing | [Test plan](20-test-strategy-and-master-test-plan.md) |
| Data | [Data plan](16-data-management-plan.md) |
| Demo | [Demo plan](26-demo-and-acceptance-plan.md) |

## 11. Closing the project

At week 13: tag the final release; delete personal data as the data plan says; keep training runs and model files outside git; write a "what we learned" section in the report.
