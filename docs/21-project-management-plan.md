# 21 — Software Project Management Plan

| Field | Value |
|---|---|
| Basis | ISO/IEC/IEEE 16326 project management plan content, tailored for a three-person course project |
| Charter | [`00-project-charter.md`](00-project-charter.md) |
| Risks | [`22-risk-register.md`](22-risk-register.md) · QA: [`23`](23-quality-assurance-plan.md) · CM: [`24`](24-configuration-and-release-plan.md) |

## 1. Overview

Deliver Zen Glasses against the course milestones (weeks 3, 6, 11, 12, 13) with the training ladder on the critical path. Team: Member 1 (team lead, ML), Member 2 (perception + backend), Member 3 (frontend, headset, report). Claude Code orchestrates implementation under spec-kit.

## 2. Life-cycle model

**Incremental, spec-driven.** Each task goes through spec-kit (specify → clarify → plan → tasks → analyze → implement), one pull request per task. Increments follow the build order; each increment leaves `main` runnable. Weekly planning, a mid-week check and an end-of-week demo to each other.

```mermaid
flowchart LR
    B[Backlog = build order<br/>+ requirements] --> S[Spec-kit task]
    S --> I[Implement tests-first]
    I --> PR[Pull request + CI]
    PR --> M[Merge to main]
    M --> R[Weekly review]
    R --> B
```

## 3. Work breakdown structure

```text
1 Project management
  1.1 Charter, plans, weekly reviews
  1.2 Milestone submissions (release.yml)
2 Documentation
  2.1 Pre-code documentation set (this set)
  2.2 Proposal (week 3)
  2.3 Final report and slides (week 13)
3 Data
  3.1 SOP download, verification, splits
  3.2 Zen Lookalikes recording (s1–s3; s4 last)
  3.3 Preprocessing pipeline + report
  3.4 Headset clips + labels
  3.5 Voice command set
  3.6 Datasheets + release
4 Training ladder
  4.1 Move prototype, package layout, smoke test
  4.2 Rungs 0–2 (baselines)
  4.3 Rungs 3–4 (fine-tuning, mining)
  4.4 Rung 5 (losses)
  4.5 Rung 6 (fine-tuning styles, LoRA)
  4.6 Rung 7 (head-camera augmentation)
  4.7 Rung 8 (stage 2)
  4.8 Search, CV, threshold calibration, export
5 Evaluation
  5.1 Evaluation scripts, CIs, tables, figures
  5.2 System trials
  5.3 Error analysis
6 Brain
  6.1 API skeleton, pairing, health
  6.2 Perception pipeline (detector, matcher, tracker)
  6.3 Memory store, sightings, where-is, forget, retention
  6.4 Enrolment (items)
  6.5 Reminders
  6.6 Faces (enrol with consent, who did I see, people reminders)
  6.7 Assistant (speech, LLM, fallback)
  6.8 Did-I rule
  6.9 Video search
7 Screens and headset
  7.1 Stills (impeccable) and approval
  7.2 Headset view
  7.3 Audience view
  7.4 Memory view
  7.5 Headset hardware build
8 Demo
  8.1 Demo script, backup video
  8.2 Rehearsals and acceptance tests
```

## 4. Schedule

Course weeks are relative; **week 3 is assumed to start on 2026-11-30** for the chart (adjust when the semester calendar is confirmed).

```mermaid
gantt
    title Zen Glasses schedule (course weeks; week 3 assumed = 2026-11-30)
    dateFormat  YYYY-MM-DD
    axisFormat  W%W
    section Milestones
    M1 Proposal               :milestone, m1, 2026-12-04, 0d
    M2 Docs baseline merged   :milestone, m2, 2026-12-11, 0d
    M3 Data ready (wk 6)      :milestone, m3, 2026-12-25, 0d
    M4 Ladder complete (wk 11):milestone, m4, 2027-01-29, 0d
    M5 Evaluation (wk 12)     :milestone, m5, 2027-02-05, 0d
    M6 Report + demo (wk 13)  :milestone, m6, 2027-02-12, 0d
    section Docs and spikes
    Documentation set         :done,   d1, 2026-11-23, 2026-12-11
    Spikes S1–S5              :        s1, 2026-11-30, 2026-12-11
    section Data
    SOP download + splits     :        da1, 2026-12-07, 5d
    Record s1–s3              :        da2, 2026-12-07, 10d
    Preprocessing + report    :        da3, after da2, 6d
    Record s4 + headset clips :        da4, 2026-12-21, 5d
    section Ladder (critical path)
    Move prototype + smoke    :crit,   l0, 2026-12-07, 5d
    Rungs 0–2                 :crit,   l1, after l0, 7d
    Rungs 3–4                 :crit,   l2, after l1, 7d
    Rung 5 losses             :crit,   l3, after l2, 7d
    Rung 6 styles             :crit,   l4, after l3, 7d
    Rung 7 augmentation       :crit,   l5, after l4, 5d
    Rung 8 stage 2 + export   :crit,   l6, after l5, 5d
    section Brain
    API + perception          :        b1, 2026-12-14, 10d
    Memory + enrol + reminders:        b2, after b1, 10d
    Faces                     :        b3, after b2, 7d
    Assistant                 :        b4, after b3, 7d
    Did-I + video search      :        b5, after b4, 5d
    section Screens and headset
    Stills + approval         :        u1, 2026-12-14, 7d
    Headset + audience views  :        u2, after u1, 14d
    Memory view               :        u3, after u2, 5d
    Headset hardware          :        u4, 2027-01-11, 5d
    section Evaluation and report
    Evaluation + trials       :        e1, 2027-01-29, 7d
    Report + slides           :        r1, 2027-01-25, 18d
    Rehearsals                :        r2, 2027-02-05, 7d
```

### 4.1 Milestone deliverables

| Milestone | Week | Deliverables | Release tag |
|---|---|---|---|
| M1 | 3 | Proposal | `milestone-week-3-proposal` |
| M2 | 3–4 | This documentation set merged | `milestone-docs-baseline` |
| M3 | 6 | Datasets, splits, preprocessing report, challenges | `milestone-week-6-data` |
| M4 | 11 | All rungs trained, configs, model choice rationale | `milestone-week-11-models` |
| M5 | 12 | Evaluation tables, figures, insights | `milestone-week-12-results` |
| M6 | 13 | Final report, demo, backup video | `milestone-week-13-final` |

## 5. Organisation and responsibilities (RACI)

R = responsible, A = accountable, C = consulted, I = informed. M1 = Member 1 (team lead), M2, M3, CC = Claude Code (orchestrator, writes code under supervision).

| Work package | M1 | M2 | M3 | CC |
|---|---|---|---|---|
| 1 Project management | A/R | C | C | I |
| 2.1–2.2 Docs and proposal | A/R | C | C | R |
| 2.3 Final report and slides | A | C | R | C |
| 3 Data | A/R | C | C | R |
| 4 Training ladder | A/R | I | I | R |
| 5 Evaluation | A/R | C | C | R |
| 6.1–6.5 Brain core | A | R | I | R |
| 6.6–6.9 Faces, assistant, did-I, video | A | R | I | R |
| 7.1–7.4 Screens | A | C | R | R |
| 7.5 Headset hardware | A | I | R | I |
| 8 Demo | A | R | R | C |

## 6. Estimates

Effort in person-days (pd), rough order of magnitude; to be re-estimated after spikes.

| WP | Estimate | Owner |
|---|---|---|
| 3 Data | 8 pd | M1 (+M2 recording help) |
| 4 Ladder | 18 pd (+ machine time per [`15`](15-ml-system-design.md) §5.3) | M1 |
| 5 Evaluation | 6 pd | M1 |
| 6 Brain | 20 pd | M2 |
| 7 Screens + headset | 16 pd | M3 |
| 2.3 Report + 8 Demo | 8 pd | M3 + all |
| 1 Management | 3 pd | M1 |
| **Total** | **~79 pd** | ≈ 26 pd per person over ~10 weeks |

## 7. Communication plan

| What | When | Who | Channel |
|---|---|---|---|
| Weekly planning (choose next spec-kit tasks) | Start of week, 30 min | All | Call / meeting |
| Mid-week check | Mid-week, 15 min | All | Chat |
| Demo to each other | End of week | All | Meeting |
| Pull request reviews | Within 24 h | Reviewer from another area | GitHub |
| Decisions | When made | Team lead | ADR or issue |
| Instructor updates | Each milestone, plus questions early (self-recorded data, ethics approval) | Team lead | Email / office hours |

## 8. Monitoring and control

- GitHub issues per task (from `tasks.md` via `/speckit-taskstoissues` when useful), labelled by WP and milestone.
- Weekly burn-up of tasks vs plan; ladder progress table (rung → status, run, result).
- Earned-schedule check at each milestone; if the ladder is > 1 week late, apply the fallback order (cut did-I → voice → faces polish), never cut a rung without an ADR.

## 9. Change control

A change to scope, a requirement, or a milestone deliverable: open an issue → team lead decides → update SRS/RTM/plan in the same pull request → record an ADR if architectural.

## 10. Supporting plans

| Plan | Document |
|---|---|
| Risk management | [`22-risk-register.md`](22-risk-register.md) |
| Quality assurance | [`23-quality-assurance-plan.md`](23-quality-assurance-plan.md) |
| Configuration management and release | [`24-configuration-and-release-plan.md`](24-configuration-and-release-plan.md) |
| Test | [`20-test-strategy-and-master-test-plan.md`](20-test-strategy-and-master-test-plan.md) |
| Data management | [`16-data-management-plan.md`](16-data-management-plan.md) |
| Demo and acceptance | [`26-demo-and-acceptance-plan.md`](26-demo-and-acceptance-plan.md) |

## 11. Closure

At week 13: final release tag; delete personal data per the data plan; archive runs and artefacts outside git; lessons learned section in the report.
