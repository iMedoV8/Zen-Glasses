# Zen Glasses

A course project for CS366 Introduction to Artificial Intelligence: smart glasses (a phone in a VR box, styled like Apple Vision) that remember what you see and remind you based on what you're looking at, powered by a model we train to tell your exact item apart from near-identical lookalikes. Start with `docs/README.md`; the build plan is `docs/implementation-plan.md`.

The rules for working here are in two files, loaded below. Follow them on every task.

@AGENTS.md
@RULES.md

**The training ladder, honest experiments and privacy come first.** Every plan says which privacy rules, experiment rules and speed targets in `RULES.md` it touches, and every change passes the local gate before it is pushed.

**Keep it simple.** The team is three students; prefer the simplest way that works, and write so a newcomer can follow.

**Before any design work** on the screens, read the "System" section of `docs/design.md` and use the `impeccable` skill. Screens are shown to the team lead as stills and built in code only after approval.

## Skills in this project

Spec-kit is the build workflow here. Do not use the GSD skills or other planning workflows.

| Skill | Use it when |
|---|---|
| `speckit-*` | Building any task: specify, plan, tasks, implement (clarify and analyze only when needed) |
| `impeccable` | Any design or interface work |
| `diagnosing-bugs` | Anything broken, failing, slow, or a training run that does not learn |
| `pr` | Writing a pull request body |
| `handoff` | Ending a session; the handoff goes to the system temp folder, never this repository |

Optional, when asked: `grill-me` (stress-test a plan), `codebase-design` (design a module's interface), `e2e` (browser tests for the screens), `codex-delegate` (hand work to Codex; you stay in charge).
