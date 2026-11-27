# Implementation Plan: [FEATURE]

**Branch**: `task/[task-id]-[short-name]` | **Date**: [DATE] | **Spec**: [link]

**Input**: Feature specification from `/specs/[###-feature-name]/spec.md`

**Note**: This template is filled in by the `/speckit-plan` command; its definition describes the execution workflow.

## In short

[Two or three plain sentences: what will be built, how, and how we will know it works. Explain any new technical term here or link the word list in docs/README.md (constitution VI).]

## Summary

[Extract from feature spec: primary requirement + technical approach from research]

## Technical Context

<!--
  ACTION REQUIRED: Replace the content in this section with the technical details
  for the project. The structure here is presented in advisory capacity to guide
  the iteration process.
-->

**Language/Version**: [e.g., Python 3.11, Swift 5.9, Rust 1.75 or NEEDS CLARIFICATION]

**Primary Dependencies**: [e.g., FastAPI, UIKit, LLVM or NEEDS CLARIFICATION]

**Storage**: [if applicable, e.g., PostgreSQL, CoreData, files or N/A]

**Testing**: [e.g., pytest, XCTest, cargo test or NEEDS CLARIFICATION]

**Target Platform**: [e.g., Linux server, iOS 15+, WASM or NEEDS CLARIFICATION]

**Project Type**: [e.g., library/cli/web-service/mobile-app/compiler/desktop-app or NEEDS CLARIFICATION]

**Performance Goals**: [domain-specific, e.g., 1000 req/s, 10k lines/sec, 60 fps or NEEDS CLARIFICATION]

**Constraints**: [domain-specific, e.g., <200ms p95, <100MB memory, offline-capable or NEEDS CLARIFICATION]

**Scale/Scope**: [domain-specific, e.g., 10k users, 1M LOC, 50 screens or NEEDS CLARIFICATION]

## Constitution Check

*GATE: Must pass before Phase 0 research. Re-check after Phase 1 design.*

[Gates determined based on constitution file]

## Privacy and security: rules touched

<!--
  REQUIRED (constitution, principle IV). Name every rule in RULES.md section 2 this change
  touches and the test that covers it. Think like an attacker: a hostile image or video,
  a hostile model download, a spoken or typed command that tries to change what is stored,
  a person who never agreed to be enrolled. If none apply, write "None" and the reason.
  Fail closed: when a check cannot run, deny.
-->

| Rule (RULES.md section 2) | How this change touches it | Response in this design | Test that covers it |
|---|---|---|---|
| [e.g. "Faces only with consent"] | [surface] | [control] | [test name] |

**Second review needed**: [yes or no; yes for faces and enrolment, "forget", or what is sent to the cloud. Done by a second teammate and the team lead]

## Experiment integrity

<!--
  REQUIRED when the task trains, tunes or evaluates a model (constitution, principle III;
  RULES.md section 3). Otherwise write "None: no training or evaluation" and delete the table.
-->

| Question | Answer |
|---|---|
| Ladder rung(s) this task adds or changes | [e.g. rung 4: batch-hard mining] |
| Datasets and splits used | [train / validation / test, and how they are kept apart: class-disjoint, session-based] |
| Can any test image leak into training or tuning? | [how this is prevented, and the test that checks it] |
| Seeds and config | [config file, seeds, how the run is repeated] |
| Metrics reported | [e.g. Recall@1/5, MAP@R with 95% CI] |
| Baseline to beat | [rung and number, or "to measure first"] |

## Performance: targets touched

<!--
  REQUIRED (RULES.md section 4). Name every target this change can
  affect, the measurement that covers it, and the baseline measured BEFORE any change.
  If none, write "None" and the reason.
-->

| Target | Why this change can affect it | Measurement | Baseline | Budget |
|---|---|---|---|---|
| [e.g. live view frames per second] | [reason] | [script or method] | [number, or "to measure first"] | [number] |

## Test levels used

<!-- unit (pure functions, data transforms, metrics), pipeline smoke test on fake data,
     API tests (FastAPI), screenshots for screens (browser end-to-end tests optional), evaluation scripts. -->

- [level]: [what it covers here]

## Who does what

<!--
  Name which team member owns each part, and who reviews it. A helper program (optional,
  for example Codex via the codex-delegate skill) never plans, claims, commits or merges.
-->

| Part | Done by | Brief or review |
|---|---|---|
| [e.g. implement tasks T005-T012] | [team member / orchestrator / Codex] | [brief file, or "review of the diff"] |

## Project Structure

### Documentation (this feature)

```text
specs/[###-feature]/
├── plan.md              # This file (/speckit-plan command output)
├── research.md          # Phase 0 output (/speckit-plan command)
├── data-model.md        # Phase 1 output (/speckit-plan command)
├── quickstart.md        # Phase 1 output (/speckit-plan command)
├── contracts/           # Phase 1 output (/speckit-plan command)
└── tasks.md             # Phase 2 output (/speckit-tasks command - NOT created by /speckit-plan)
```

### Source Code (repository root)
<!--
  ACTION REQUIRED: Replace the placeholder tree below with the concrete layout
  for this feature. Delete unused options and expand the chosen structure with
  real paths (e.g., apps/admin, packages/something). The delivered plan must
  not include Option labels.
-->

```text
# Replace with the real paths this task touches. Repository layout:
src/zen_glasses/       # Python package: data, models, training, evaluation, perception, memory
├── data/              # dataset loading, preprocessing, splits
├── models/            # embedding models and losses
├── train/             # training ladder runs
├── evaluate/          # metrics and evaluation scripts
├── perception/        # detector, faces, voice
├── memory/            # sightings, reminders, forget (SQLite)
└── api/               # FastAPI "brain"
configs/               # one YAML per experiment / ladder rung
tests/
├── unit/
├── pipeline/          # end-to-end smoke tests on fake data
└── api/
src/zen_glasses/api/static/  # plain HTML/CSS/JS pages served by the brain (when built)
```

**Structure Decision**: [Document the selected structure and reference the real
directories captured above]

## Complexity Tracking

> **Fill ONLY if Constitution Check has violations that must be justified**

| Violation | Why Needed | Simpler Alternative Rejected Because |
|-----------|------------|-------------------------------------|
| [e.g., 4th project] | [current need] | [why 3 projects insufficient] |
| [e.g., Repository pattern] | [specific problem] | [why direct DB access insufficient] |
