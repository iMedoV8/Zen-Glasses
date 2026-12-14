# Zen Glasses: rules for agents working in this repository

Zen Glasses is a course project for CS366 Introduction to Artificial Intelligence. A phone in a VR box becomes Apple-Vision-style glasses that remember what the wearer sees and remind them based on what they are looking at. Its core is a model **we train** to recognise a specific item among near-identical lookalikes (deep metric learning on Stanford Online Products, then on public objects filmed in many places, CORe50, Decision 24).

The team is three students at a normal university level; keep everything simple enough for them to follow. "The team lead" is the person who maintains this repository; decisions these files call theirs are theirs. The team lead also does the training and the brain; the other two are the data worker and the screens worker. The course grades the problem (10%), public data and preparation (20%), model building with tuning and cross-validation (40%), evaluation (20%) and the report (10%). The instructor values **training and training techniques** most.

If code and documents disagree, or two documents disagree, stop and report it. Do not pick one silently.

The rules that gate every change are in [RULES.md](RULES.md).

## Documents

| Document | What it holds |
|---|---|
| `README.md` | The public front page. Its licence files are `LICENSE` (MIT) and `THIRD_PARTY_NOTICES.md` |
| `docs/README.md` | **Start here**: the project in a few minutes, and links to everything |
| `docs/implementation-plan.md` | The build plan: three roles, their phases, setup, how a task is built |
| `docs/design.md` | The approved design and the Decisions table |
| `docs/requirements.md` | Every requirement, with a readable tag (like `ask-one-picture`); specs and tests link to these tags |
| `docs/training-and-data.md` | The training ladder, datasets, consent, the evaluation protocol |
| `docs/system.md` | Code folders, requests and live messages, database, screens, privacy measures |
| `docs/demo-and-report.md` | The demo script, the 15 demo checks, the report outline |
| `docs/archive/` | Older, detailed documents; not maintained. The active documents win |
| `.specify/memory/constitution.md` | The principles every spec, plan and task list follows |
| `specs/NNN-<name>/` | One folder per task: spec, plan, tasks |
| `../Ai project ideas/` (sibling, not in git) | The earlier prototype, moved here by the first task |

## Tech stack

"Decided" means the team lead chose it. "Open" is not settled: do not build on it as if it were.

| Part | Choice | Status |
|---|---|---|
| Language and runner | Python 3.12, `uv` | In use |
| Training | PyTorch + timm; DINOv3-small ([Decision 2](docs/design.md#decisions); DINOv2-small kept for comparison); the training ladder rungs 0–8 ([training and data §2](docs/training-and-data.md#2-the-training-ladder)); Optuna; cross-validation | Decided |
| Datasets | Stanford Online Products; CORe50 and PODS (public; they replace our own Zen Lookalikes, Decision 24); room backgrounds for augmentation (ARKitScenes, Hypersim); headset clips; voice command set | Decided |
| Seeing | YOLO-World (objects); OpenCV YuNet + SFace (faces); all pretrained | Decided |
| Voice | Cloud speech-to-text (faster-whisper on the laptop as the backup) → cloud language model with tool calling → simple fixed-phrase rules; typing always works | Decided (Decision 13, Decision 14) |
| Cloud | Cloud speech-to-text, a cloud language model and a cloud vision model, only on request; free tiers allowed | Decided (Decision 13); provider Groq, chosen by the team lead on 3 December 2026 (quick test "Cloud provider") |
| Brain | FastAPI, WebSockets, SQLite | Decided |
| Pages | Plain HTML, CSS and JavaScript served by the FastAPI brain: `/headset` (an iPhone Home Screen web app), `/audience`, `/memory`, `/pair`; HTTPS with a mkcert certificate; Streamlit lab app for training only | Decided (Decision 16, Decision 17) |
| Quality | ruff, pytest, gitleaks, GitHub Actions (`checks.yml`, `release.yml`) | In use |
| Package layout | `src/zen_glasses/` (the pages are in `api/static/`), `configs/`, `tests/` ([system §2](docs/system.md#2-code-folders)) | Decided |
| Where training runs | Kaggle or Colab notebooks, the team lead's Legion laptop (NVIDIA GPU), or Amazon SageMaker training jobs (paid) for rungs 5 to 8 and the rung 4 check they need (rungs 7 and 8 added by Decision 24); the trained model runs on the demo laptop (M5 MacBook Air) | Decided (Decision 11) |
| Hand tracking, Ollama, LFW check | Not used | Cut (Decisions 9 and 14) |

## Build order

The training ladder is never cut.

1. **Move the prototype here**, with its tests and the fake-data smoke test passing.
2. **Training ladder** (data first, then the models).
3. **Sightings log** → where did I leave it, teach a new item, item reminders, forget.
4. **Faces**: naming, who did I see, person reminders.
5. **Voice assistant** (typing always works) and ask about what I see.
6. **"Did I do it today?"** rule and video search.
7. **Screens and headset** polish, backup video, two full rehearsals.

Every task needs the team lead's go-ahead. Do not start a task whose dependencies are not done.

## How a task is built: spec-kit

Every task goes through spec-kit before code. The steps:

| Step | Command | What it produces |
|---|---|---|
| 1 | `/speckit-specify` | `specs/NNN-<name>/spec.md`: what the task must do, linking requirement tags in `docs/requirements.md` |
| 2 | `/speckit-plan` | `plan.md`: how it is built, and which privacy rules, experiment rules and speed targets it touches |
| 3 | `/speckit-tasks` | `tasks.md`: small steps, tests listed before the code they check |
| 4 | `/speckit-implement` | The code, tests first |

Use `/speckit-clarify` only when the spec has open questions (the team lead answers them; never guess a decision). Use `/speckit-analyze` only for large tasks. The team lead sees the spec, plan and tasks before step 4.

A spec links to the requirement tags it covers; it never restates them. A changed requirement is updated in `docs/requirements.md` in the same pull request.

## How to work

- Read `docs/README.md`, then the documents your task touches. Before anything a user sees, read the "System" section of `docs/design.md` and use the `impeccable` skill.
- Use the names in the documents exactly (feature names, rung numbers, dataset names).
- Tests first. Show each test failing before the code that makes it pass.
- Build only what the task covers. No extra features, no drive-by refactors.
- Never delete, weaken or skip an existing test. If one looks wrong, report it.
- One task, one pull request, on branch `task/<task-id>-<short-name>`.
- Never invent results, numbers or citations. Say what is not yet measured.
- When something is unclear, ask the team lead, with a recommended answer first. Look up facts yourself.

## Rules of this repository (do not break these)

- **The training ladder comes first.** No feature, screen or polish task takes time from it.
- **Test sets are touched once.** Tuning and model choice use validation data only. Splits are by product (SOP), by object (PODS) or by session (CORe50 and headset clips; the same CORe50 objects appear in every session on purpose, but no picture or session is in two splits), and a test checks there is no overlap.
- **Every reported number is repeatable**: a config in `configs/`, fixed seeds, the commit, and the output file.
- **Pretrained vs trained by us is always labelled**, in code, in the app and in the report.
- **No data, weights, recordings or secrets in git.** Small result tables (`results/*.csv`) and report figures are allowed. A test checks this.
- **No face or voice of a person in the repository, ever.**
- **Strangers stay "unknown"** (only faces the wearer names are learned), and "forget" deletes what [Decision 22](docs/design.md#decisions) lists and says what may remain.
- **Cloud on request** ([Decision 13](docs/design.md#decisions)). The live stream, face fingerprints and the memory database never leave the laptop. Only command audio and text, one picture per explicit "ask" (not blurred), and the records that match a memory question go to the cloud, and one setting turns cloud use off.
- **A wrong label is worse than no label.** Below the threshold, say "not sure".
- **"Last seen" is never "it is there now".**

## Working principles

- **Write plain.** Short, plain sentences a teammate new to the topic can follow. Names, never bare codes: requirements by tag, decisions as "Decision 13 (cloud only on request)". Explain every technical term the first time, or link to the word list in `docs/README.md`. Each document starts with an "In short" box.
- **Keep it simple.** Prefer the simplest design that does the job. Do not add an abstraction, tool or document until there is a real need for it.
- **No fix before a failing reproduction.** For a bug, slowdown or training run that does not learn, first make a quick repeatable way to show it (for training: a single batch it should learn by heart), then the test, then the fix. Measure before optimising.
- **Think like an attacker.** What can a hostile picture, video, model download, spoken command or a person who never agreed do with this code? When a check cannot run, deny.
- **Research from primary sources** (papers, official documentation), with a link for every claim.

## Helpers

Claude Code is the main coding assistant. Codex may help through the `codex-delegate` skill (optional); a helper never claims a task, commits, pushes or merges.

## Commands

- `make setup`: install the environment with `uv sync`
- `make check`: lint, formatting and tests (what the pipeline runs)
- `make smoke`: run the fake-data pipeline on CPU
- `make brain`: start the brain over HTTPS
- `make download-model`: download our trained model (`iMedoV8/Zen`) into `artifacts/zen-ft/` with SHA-256 verification
- `make upload-deck`: put the presentation on `main` online, with the people photo (only on the team lead's laptop)
- `make security`: secret scan of the repository history (`gitleaks`)
- `make format`: apply formatting

Not built yet: `make bench` and the web checks. Each is added by the task that first needs it, and joins `make check` and `checks.yml` there.

## When you finish

State plainly: what you built, what you ran and its result, and what is not done or not tested.
