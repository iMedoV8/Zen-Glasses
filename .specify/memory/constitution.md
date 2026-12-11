# Zen Glasses Constitution

These principles bind every spec, plan and task list made with spec-kit in this repository. The fuller rules are in `AGENTS.md` and `RULES.md`.

## Core Principles

### I. The documents are the source of truth

`docs/design.md` says what Zen Glasses is; `docs/requirements.md` says exactly what each feature must do. One task is one spec-kit feature. A spec links to the requirement tags it covers; it never restates or contradicts them. When a spec needs a document changed, or two documents disagree, work stops and the team lead decides.

### II. Tests first (NON-NEGOTIABLE)

Tests are written before the code and seen to fail. Training is checked by a smoke test on fake data. No existing test is deleted, weakened or skipped. Tests never hold a real person's face or voice, and never call a real cloud model (use the fake provider).

### III. Honest experiments (NON-NEGOTIABLE)

Every reported number comes from a repeatable run (config, seeds, commit). Splits are by product (public data) or session (our data), checked by a test. Test sets are used only for the final number. Each rung is compared with the one before on the same splits. Pretrained vs trained by us is always said. Failures are reported.

### IV. Privacy (NON-NEGOTIABLE)

Strangers stay "unknown": only faces the wearer names are learned (no consent step, [Decision 18](../../docs/design.md#decisions)), though a stranger may appear in the background of a saved snapshot ([Decision 19](../../docs/design.md#decisions)) or of an item's teaching close-up, which is kept until the item is forgotten ([Decision 20](../../docs/design.md#decisions)); "forget" deletes what [Decision 22](../../docs/design.md#decisions) lists and says what may remain. The live stream, face fingerprints and the memory database stay on the laptop; the cloud gets only, on request, the command audio and text, one picture per explicit "ask" (not blurred), and the records that match a memory question ([Decision 13](../../docs/design.md#decisions), changed). Text from speech or a model is data, acting only through the fixed commands. Nothing personal or secret is committed. When a check cannot run, deny.

### V. The training ladder comes first

The training ladder and its evaluation are built first and never cut. If time runs short, features fall back in reverse build order.

### VI. Simple and plain

Build only what the task covers, the simplest way that works; add no abstraction, tool or document without a real need. Write short, plain sentences, use names instead of codes, explain every new term, and open every spec and plan with an "In short" section. The team is students: a newcomer must be able to follow.

## Quality gates

1. **Before screens are built:** stills exist and the team lead approved them.
2. **Before code:** the spec, plan and task list exist and the team lead has seen them.
3. **Before a push:** the local gate in `RULES.md` passes.
4. **On every pull request:** the required checks pass; a red or skipped check blocks the merge.

## Workflow

`/speckit-specify` → `/speckit-plan` → `/speckit-tasks` → `/speckit-implement`, with `/speckit-clarify` when the spec has open questions and `/speckit-analyze` for large tasks. Feature folders are `specs/NNN-<name>`; branches are `task/<task-id>-<short-name>`; one task, one pull request, squash merged.

## Governance

This constitution governs all spec-kit work here. Where it and the design differ, the design wins and this file is corrected. It changes only with the team lead's approval, and the version is raised each time.

**Version**: 0.8.0 | **Drafted**: 2026-11-23 | **Amended**: 2026-12-01 (Decision 22, what "forget" deletes); 2026-11-29 (Decisions 19 and 20, whole-picture snapshots and teaching close-ups) | **Ratified**: not yet
