# Zen Glasses — rules for agents working in this repository

Zen Glasses is a course project for CS366 Introduction to Artificial Intelligence ("Applications of Machine Learning in Solving Real-world Problems"). A phone in a VR box becomes Apple-Vision-style glasses that remember what the wearer sees and remind them based on what they are looking at. Its core is a model **we train** to recognise a specific item among near-identical lookalikes (deep metric learning on Stanford Online Products, then on our own lookalike recordings).

The team is three students. "The team lead" in these files is the person who maintains this repository; decisions these files call theirs are theirs. The course grades problem choice (10%), public data and preprocessing (20%), model building with several algorithms, tuning and cross-validation (40%), evaluation (20%) and the report (10%). The instructor values **training and training techniques** most.

If code and documents disagree, or two documents disagree, stop and report it. Do not pick one silently.

**The training ladder, honest experiments and privacy are requirements, not clean-up work.** The gates are in [RULES.md](RULES.md) and they bind every change.

## Documents

| Document                                    | What it holds                                                                     |
| ------------------------------------------- | --------------------------------------------------------------------------------- |
| `docs/design.md`                            | The approved design: features, training ladder, datasets, evaluation, system, build order, risks |
| `docs/proposal.md`                          | The week-3 course proposal                                                        |
| `docs/README.md`                            | Map of the full pre-code documentation set (00–28, ADRs, OpenAPI, datasheets)     |
| `docs/04`, `docs/05`, `docs/08`             | Requirements with IDs and the traceability matrix; specs link to these IDs        |
| `.specify/memory/constitution.md`           | The principles every spec, plan and task list follows                             |
| `specs/NNN-<name>/`                         | One folder per task: spec, plan, tasks                                            |
| `../Ai project ideas/` (sibling, not in git) | The earlier prototype: training pipeline, baselines, cropping, Streamlit app, tested on fake data. Moved here by the first task. |

## Tech stack

"Decided" means the team lead chose it (in `docs/design.md` or later). "In use" means the prototype already uses it. "Proposed" and "Open" are not settled: do not build on them as if they were.

| Part                       | Choice                                                                                       | Status                         |
| -------------------------- | -------------------------------------------------------------------------------------------- | ------------------------------ |
| Language and runner        | Python 3.12, `uv` for environments and running                                               | In use                         |
| Training                   | PyTorch + timm; DINOv2-small backbone; triplet loss first                                    | In use                         |
| Training ladder            | From-scratch ResNet-18 → frozen DINOv2 → linear probe → fine-tuning → mining → loss comparison → fine-tuning styles (incl. LoRA) → head-camera augmentation → stage 2 on own data | Decided (`docs/design.md`)     |
| Tuning                     | Optuna; cross-validation over class folds and recording sessions                             | Decided                        |
| Datasets                   | Stanford Online Products; our own "Zen Lookalikes" (released with a datasheet); headset clips; LFW for the face check | Decided                        |
| Object detection           | YOLO-World (pretrained, not trained by us)                                                   | In use                         |
| Faces                      | OpenCV YuNet + SFace (pretrained), few-shot enrolment                                        | Decided                        |
| Voice assistant            | faster-whisper (speech to text) + Ollama with tool calling; fixed-command fallback; typing always works | Decided                        |
| Hand tracking              | Not used; "did I do it?" uses an "up close for 2 s or more" rule                             | Decided (cut)                  |
| Backend                    | FastAPI, WebSockets, SQLite                                                                  | Decided                        |
| Screens                    | Next.js: `/headset` (stereo, Vision-style glass cards) and `/audience`                        | Decided                        |
| Lab app                    | Streamlit                                                                                    | In use (prototype)             |
| Lint, format, tests        | ruff (lint and format), pytest                                                               | Decided (this setup)           |
| Pipeline                   | GitHub Actions: `checks.yml` on every pull request, `release.yml` for milestone submissions  | In use                         |
| Package layout             | `src/zen_glasses/` package, `configs/`, `tests/`, `web/`                                        | Proposed; settled by the first task |
| Experiment tracking        | CSV logs and `results/` tables per rung                                                      | Open                           |
| Hosting of the repository  | GitHub; public or private                                                                    | Open                           |
| Requirement IDs            | `FR-AREA-NNN` / `NFR-AREA-NNN` in `docs/04` and `docs/05`; traced in `docs/08`                  | Decided 2026-11-23             |

## Build order

From `docs/design.md`. The training ladder is never cut.

1. **Move the prototype here** into the agreed layout, with its tests and the fake-data smoke test passing.
2. **Training ladder** on Stanford Online Products and our lookalike recordings (course milestones: data by week 6, models by week 11).
3. **Sightings log** → where did I leave it, teach a new item, object reminders, forget.
4. **Faces**: naming, who did I see, people reminders.
5. **Voice assistant**, with the typing path as fallback.
6. **"Did I do it today?"** rule.
7. **Headset and audience screens**, Vision-style polish, backup video, two full rehearsals.

Every task needs the team lead's go-ahead. Do not start a task whose dependencies are not done.

## How a task is built: spec-kit

Every task is built through spec-kit. No code is written without a spec, a plan and a task list that the team lead has seen. The skills are in `.claude/skills/speckit-*`; the principles are in `.specify/memory/constitution.md`.

| Step | Command              | What it produces                                                                                                   |
| ---- | -------------------- | ------------------------------------------------------------------------------------------------------------------ |
| 1    | `/speckit-specify`   | `specs/NNN-<name>/spec.md`. One task is one feature folder.                                                        |
| 2    | `/speckit-clarify`   | Open questions answered by the team lead, not guessed.                                                             |
| 3    | `/speckit-plan`      | `plan.md`: structure, data, the privacy rules, experiment rules and performance targets the task touches.          |
| 4    | `/speckit-tasks`     | `tasks.md`, tests listed before the code they check.                                                               |
| 5    | `/speckit-analyze`   | Consistency check. Fix findings before step 6.                                                                     |
| 6    | `/speckit-implement` | The code, tests first.                                                                                             |

A spec links to the documents and issues it relies on, and to the requirement IDs in `docs/04` and `docs/05`. It never restates or replaces them. A changed requirement updates `docs/04`/`docs/05` and `docs/08` in the same pull request.

## Before you write code

1. Read `docs/design.md`, and the course guidelines' grading criteria it summarises.
2. Read the "System" section of `docs/design.md` before touching anything a user sees.
3. Use the names in `docs/design.md` exactly (feature names, ladder rung numbers, dataset names), in code, configs and the report.
4. If something is unclear or contradictory, ask. Do not guess.

## How to work

- Tests first. Show each test failing before the code that makes it pass.
- Build only what your task covers. No extra features, no drive-by refactors.
- Never delete, weaken or skip an existing test. If one looks wrong, report it.
- Keep changes inside the paths your task names.
- One task, one pull request, on branch `task/<task-id>-<short-name>`.
- Never invent results, numbers or citations. Say what is unverified or not yet measured.

## Rules of this repository (do not break these)

- **The training ladder comes first.** No feature, screen or polish task takes time from it.
- **Test sets are touched once.** Tuning and model choice use validation data only. Splits are class-disjoint (public data) or session-based (our data), and a test checks there is no overlap.
- **Every reported number is repeatable**: a config in `configs/`, fixed seeds, the commit, and the output file it came from.
- **Pretrained vs trained by us is always labelled**, in code, in the app and in the report.
- **No data, weights or recordings in git.** Datasets, videos, crops, snapshots, model weights and run outputs stay out of the repository (`.gitignore`, and a test checks it). Small result tables (`results/*.csv`) and figures for the report are allowed.
- **No face or voice of a person in the repository, ever.** Our own recordings of people stay on the recorder's machine.
- **Only people who agreed are enrolled**, and "forget" removes every trace: embeddings, sightings, snapshots and reminders.
- **Everything runs on the laptop.** No camera frame, face, voice or memory is sent to a cloud service.
- **A wrong label is worse than no label.** The glasses name an item or person only above a confidence threshold; otherwise they say "not sure".
- **"Last seen" is never "it is there now".** Memory answers say when and where something was seen.

## Working principles

These hold on every task, whether or not a skill is invoked.

- **Design deep modules.** Put a lot of behaviour behind a small interface. Test through the interface only. Do not add an abstraction until two real uses exist.
- **No fix before a failing reproduction.** For any bug, slowdown or training run that does not learn, first build one fast, repeatable command that shows the exact symptom (for training: a tiny run on fake data or a single batch it should overfit). Write the regression test before the fix. Measure a baseline before optimising. Remove all debug output before finishing.
- **Review on two separate axes.** Standards: does the change follow these rules and `RULES.md`? Spec: does it do what the spec says, nothing missing and nothing extra? Report the two separately.
- **Think like an attacker on every change.** What can a hostile image, video or model download, a spoken command, or a person who never agreed do with this code? Fail closed: when a check cannot run, deny.
- **Research from primary sources.** Papers, official documentation and source code, with a link or citation for every claim. Say plainly what was not verified.
- **Ask about decisions, look up facts.** Put each decision to the team lead with a recommended answer first. Never ask for something you could read yourself.
- **Pull request body.** Summary, evidence (before and after: numbers, plots or screenshots, then test output), merge danger (reversible or not, and what could break), plus the fields in `RULES.md` §7.

## Orchestrator and helper

When two coding programs work together here, one orchestrates and plans and the other is a helper. Claude Code orchestrates and Codex helps through the `codex-delegate` skill. The helper never claims a task, commits, pushes or merges.

## Commands

- `make setup` — install the environment with `uv sync`
- `make check` — lint, formatting and tests (what the pipeline runs)
- `make security` — secret scan of the repository history (`gitleaks`)
- `make format` — apply formatting
- `make docs` — rebuild the Word exports in `docs/export/` from the Markdown

Not built yet: the fake-data smoke test of the training pipeline, the evaluation report script, the screens' checks and end-to-end tests. Each is added by the task that first needs it, and joins `make check` and `checks.yml` in that task.

## When you finish

State plainly: what you built, what you ran and its result, and what is not done or not tested.
