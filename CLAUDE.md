# Zen Glasses

A course project for CS366 Introduction to Artificial Intelligence: smart glasses (a phone in a VR box, styled like Apple Vision) that remember what you see and remind you based on what you're looking at, powered by a model we train to tell your exact item apart from near-identical lookalikes. Start with `docs/design.md`; the course proposal is `docs/proposal.md`.

The rules for working here are in two files, loaded below. Follow them on every task.

@AGENTS.md
@RULES.md

**The training ladder, honest experiments and privacy come first.** Every plan says which privacy rules in `RULES.md` §3, which experiment rules in §4 and which performance targets in §5 it touches, and every change passes the local gate in `RULES.md` §6 before it is pushed.

**Before any design work** on the headset or audience screens, read the "System" section of `docs/design.md`. Use the `impeccable` skill for all interface work; it is required, not optional. Screens are shown to the team lead as stills and built in code only after approval.

## Skills in this project

Spec-kit is the build workflow here. Do not use the GSD skills or other planning workflows.

| Skill                           | Use it when                                                                        |
| ------------------------------- | ---------------------------------------------------------------------------------- |
| `speckit-*`                     | Building any task: specify, clarify, plan, tasks, analyze, implement               |
| `impeccable`                    | Any design or interface work (headset view, audience view)                         |
| `grill-me` (it runs `grilling`) | The team lead wants a plan or decision stress-tested before it is recorded         |
| `codebase-design`               | Designing a module's interface                                                     |
| `diagnosing-bugs`               | Anything broken, failing, slow, or a training run that does not learn              |
| `e2e`                           | End-to-end tests for the screens, once they exist                                  |
| `pr`                            | Writing a pull request body (add the fields `RULES.md` §7 requires)                |
| `handoff`                       | Ending a session; the handoff goes to the system temp folder, never this repository |
| `codex-delegate`                | Handing implementation, a second opinion or a code review to Codex. You stay the orchestrator. |

The principles of these skills that must hold all the time are written into `AGENTS.md` under "Working principles", so they apply without the skill being invoked.
