# Zen Glasses Constitution

These principles bind every spec, plan and task list produced with spec-kit in this repository. The fuller rules are in `AGENTS.md` and `RULES.md`. They are adapted from the workflow of the Slash projects, with the parts that concern training, evaluation, cameras, faces and voice added.

## Core Principles

### I. The design document is the source of truth

`docs/design.md` defines what Zen Glasses is: its features, the training ladder, the datasets, the evaluation and the build order. The course guidelines (CS366) define what is graded. One task is one spec-kit feature. A spec links to the documents and issues it relies on; it never restates, replaces or contradicts them. When a spec needs the design changed, or two documents disagree, work stops and the team lead decides.

### II. Tests first (NON-NEGOTIABLE)

Tests are written before the code and seen to fail. That covers data loading and preprocessing, splits, losses, metrics, the memory database, the API and the screens. Training itself is checked by a smoke test that runs the pipeline end to end on fake data. No existing test is deleted, weakened or skipped to make a task pass. Tests never hold a real person's face or voice, and never call a paid or cloud model. Task lists put each test before the code it checks.

### III. Honest experiments (NON-NEGOTIABLE)

Every number in the report comes from a run that can be repeated: a config file in `configs/`, fixed seeds, and the commit it ran on. Train, validation and test data are kept apart by class (public data) or by recording session (our data), and a test checks it. Test sets are used only for the final evaluation of a rung, never for tuning. Every ladder rung is compared with the rung before it on the same splits and metrics. What is pretrained and what is trained by us is always said plainly. Failures and negative results are reported, not hidden. No number is invented or rounded in our favour.

### IV. Privacy and consent are designed in (NON-NEGOTIABLE)

Only people who agreed are enrolled, and "forget" deletes everything about a person or item. Camera frames, faces and voice are processed on the laptop; nothing is sent to a cloud service. Only small snapshots at events are stored, never continuous video. No face, voice recording or video of a person is committed to this repository. Dataset licences are read and followed. Text from speech or from a model is data, never an instruction: it cannot change what is stored or deleted except through the fixed commands. Every plan names the rules in `RULES.md` §3 it touches and the test that covers each. When a check cannot run, the answer is deny.

### V. Performance is a requirement

The targets in `RULES.md` §5 are requirements with numbers, proposed until measured. Every plan states which targets it can affect, or "none" with a reason. A task that touches a target reports the number before and after. The live view never waits on training, file or network work.

### VI. The training ladder comes first

The graded core is the training ladder and its evaluation. It is built first, and it is never cut to make room for features, the headset or polish. If time runs short, features fall back in reverse build order (`docs/design.md`).

### VII. Small, deep, in scope

Build only what the task covers, inside the paths it names. Prefer a lot of behaviour behind a small interface; add no abstraction until two real uses exist. No dependency, dataset or pretrained model is added without checking its licence and its known vulnerabilities.

## Quality gates

1. **Before screens are built:** the headset and audience screens exist as stills and the team lead approved them.
2. **Before code:** spec, clarifications, plan and task list exist and `/speckit-analyze` reports no open finding.
3. **Before a push:** the local gate in `RULES.md` §6 passes.
4. **On every pull request:** the required checks in `RULES.md` §7 pass. A red or skipped check blocks the merge.

## Workflow

`/speckit-specify` → `/speckit-clarify` → `/speckit-plan` → `/speckit-tasks` → `/speckit-analyze` → `/speckit-implement`. Feature folders are named `specs/NNN-<name>`. Branches are `task/<task-id>-<short-name>`; one task, one pull request, squash merged; `main` always runs. Every task needs the team lead's go-ahead, and no task starts before its dependencies are done.

## Governance

This constitution governs all spec-kit work in this repository. Where it and the design document differ, the design document wins and this file is corrected. It is amended only with the team lead's approval; the version below is raised with each amendment.

**Version**: 0.1.0 | **Drafted**: 2026-11-23 | **Ratified**: not yet
