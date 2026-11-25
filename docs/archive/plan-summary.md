# Zen Glasses — the whole plan on one page

> **In short.** Smart glasses made from a phone in a VR box. You can ask them anything about what you see, and unlike other smart glasses they know **your** things: which bottle is yours, where you left your keys, what you wanted to remember. The part that recognises your things is a model **we train ourselves**, and that training is what the course grades most.
>
> This page summarises every other document and links to it. If this page and a full document disagree, the full document is right (and tell the team lead). Status: **draft**, 2026-11-24. No product code is written yet.

## 1. Why this project scores well

The course (CS366 Introduction to AI) grades five things:

| What is graded | Weight | How we cover it |
|---|---|---|
| Choosing a real problem | 10% | People lose things and mix up identical items; we show a live demo |
| Public data and preparing it | 20% | A big public dataset (Stanford Online Products), plus our own dataset that we publish |
| Building and tuning models | 40% | The **training ladder**: 9 steps, each adds one training technique and measures what it adds |
| Evaluating the results | 20% | Scores with error ranges on three test sets, plus live trials of every feature |
| The report | 10% | Written to follow these five points ([report outline](27-final-report-outline.md)) |

The instructor cares most about **training and training techniques**, so the training ladder is never cut.

## 2. What the glasses do

| Feature | Example | What does the work |
|---|---|---|
| **Which one is mine?** | Four identical bottles; only yours gets a label. A switch shows the same scene with an untrained model, so you see what training adds | **Our trained model** |
| **Where did I leave it?** | "Where are my keys?" → "Last seen on the shelf at 14:28" + a photo | A log of everything the glasses saw, using our model |
| **Teach a new item** | "This is my charger" → recognised after about 10 pictures, no retraining | Our model |
| **Item reminders** | Look at your bag → "Pack the charger" pops up and is read aloud | Our model + saved reminders |
| **People** | Learn a person's face (only if they agree), "who did I see today?", reminders about people | Ready-made face models (not trained by us) |
| **Voice assistant** | "Remind me to ask Omar about the deadline" | Speech becomes text on the laptop; a cloud AI picks the command; a local AI and simple rules are backups. Typing always works |
| **Ask about what I see** | "What is this?", "Read this sign", "Translate this menu" | A cloud AI that understands pictures. One picture per question, with faces blurred first |
| **Did I do it today?** | "Did I take my medicine?" → "Seen held up close at 08:14" | Rule: the item was held close to the camera for 2 seconds or more |
| **Forget** | "Forget Omar" → every trace deleted | The memory database |
| **Video search** | Upload a walk-through video and ask where something was | Our model on the video |

**Cut:** hand tracking (too fragile, and not about training).

Each feature is broken into requirements with short readable tags, like `ask-blur-faces`, in the [requirements list](04-software-requirements-specification.md) (101 of them). How fast, private and safe it must be is in the [quality requirements](05-non-functional-requirements.md) (49).

## 3. The training ladder (the 40%)

**What it is:** a sequence of training experiments. Each step (we call it a **rung**) keeps everything from the step before and adds one technique, then we measure whether it helped. That way the report can say exactly what each technique is worth.

We train on **Stanford Online Products** (SOP): 120,000 photos of 22,600 products. The products used for testing never appear in training, so the test shows whether the model works on things it has never seen. Full details: [ML design](15-ml-system-design.md).

| Rung | What it adds | In plain words |
|---|---|---|
| 0 | ResNet-18 trained from scratch with triplet loss | A model that starts knowing nothing. Shows how much a pretrained start helps |
| 1 | Frozen DINOv2-small + nearest neighbour | A strong ready-made model used as-is: compare fingerprints, pick the closest. Baseline A |
| 2 | Frozen features + logistic regression | The same model with a simple classifier on top. Baseline B |
| 3 | Fine-tune the last 2 blocks with triplet loss | Start training the ready-made model on our task |
| 4 | + batch-hard mining | Train mostly on the hardest lookalikes |
| 5 | Compare five losses | Try five ways of scoring "same vs different" and keep the best |
| 6 | Fine-tuning styles, including LoRA | Train a little, the whole model, or small add-on layers (LoRA); keep the best |
| 7 | Head-camera augmentation | Add fake blur, low light and tilt so it copes with a moving head |
| 8 | Second stage on our own lookalike data | Finish training on our own recordings |

**Words used here:**
- **Triplet loss**: training shows the model three pictures (one item, the same item again, a different item) and pushes the matching pair closer than the non-matching one.
- **Fingerprint (embedding)**: a list of numbers the model makes from a picture. Pictures of the same thing get similar numbers.
- **Fine-tuning**: continuing to train a ready-made model on our own task.
- **Settings search**: we tune each rung's settings with Optuna (a tool that tries settings automatically), using validation data only. Validation data is a slice of the training data we hold back for tuning.

## 4. Data (the 20%)

| Dataset | What we use it for | Datasheet |
|---|---|---|
| Stanford Online Products (public) | Training and testing on unseen products | [sop](datasheets/sop.md) |
| **Zen Lookalikes** (ours, published) | Final training step and a real-world test | [zen-lookalikes](../datasheets/zen-lookalikes.md) |
| Headset clips (ours) | Testing on footage filmed through the glasses | [headset-clips](datasheets/headset-clips.md) |
| LFW (public face photos) | Checking the ready-made face model | [lfw](datasheets/lfw.md) |
| Voice commands (ours, about 50 sentences) | Testing the voice assistant | [voice-commands](datasheets/voice-commands.md) |

A **datasheet** is a short document that says where a dataset came from, what is in it and how it may be used.

How we prepare the data: cut videos into pictures, crop out each object, drop blurry crops and near-duplicates, and split the data so nothing leaks between training and testing (our recordings are split by recording session, never by single frame). Recording rules, consent and storage: [data plan](16-data-management-plan.md).

## 5. How we evaluate (the 20%)

| Question | How we measure it |
|---|---|
| How much does each rung help? | Recall@1, Recall@5 and MAP@R for each rung on the three test sets, with 95% confidence intervals |
| Does it still work through the glasses? | Score on clean photos vs score on headset footage |
| Can it learn new items without retraining? | Test with items it never saw: ours vs the untrained model |
| Do reminders fire on the right lookalike? | 40 tries: right / wrong / missed |
| Faces | Accuracy on LFW; strangers must never be named |
| Voice | 50 sentences: was the right command chosen? Cloud AI vs local AI vs simple rules; how many words were misheard |
| Ask about what I see | About 30 questions: right / wrong / refused; how long the answer takes; every face blurred |
| Speed | Pictures handled per second; time until a reminder appears |

**Words used here:**
- **Recall@1**: how often the right item comes out first. **Recall@5**: how often it is in the top 5. **MAP@R**: a stricter score that also rewards ranking all correct matches high.
- **95% confidence interval**: the range the true score very likely sits in. It shows whether a difference between two rungs is real or could be luck.

The test data is used **once per rung**, only for the final number; all tuning uses validation data. Full method: [evaluation protocol](17-experiment-and-evaluation-protocol.md). Each model's strengths and limits: [model cards](18-model-cards.md).

## 6. How the system works

```text
Phone in VR box (/headset page)            Laptop "brain" (the app on the laptop)
camera ── about 4 pictures a second ──▶    object detector finds things ─▶ our model says which one
                                           face models (only people who agreed)
labels, reminders, replies ◀────────────   memory database: sightings, reminders, people
spoken replies                             speech turned into text (stays on the laptop)
                                                   │ only when you ask:
                                                   ▼
                                           Cloud AI: command text → language model
                                                     one face-blurred picture → vision model

Projector (/audience page) ◀── what the wearer sees + scores, live log, trained/untrained switch
Laptop browser (/memory page) ◀── items, people, timeline, reminders, forget, video search
```

**What leaves the laptop:** only two things, and only when you ask: the text of a command, and one picture (every face blurred) for "ask about what I see". The live camera stream, faces, voice recordings and memory never leave. Without internet, everything we trained still works. This rule is [Decision 13 (cloud only on request)](adr/0013-hybrid-cloud-on-request.md).

More detail: [architecture](09-architecture.md), [design description](11-software-design-description.md), [database design](12-data-design-erd.md), [API](13-api-specification.md) (how the pages talk to the laptop app), [screens](14-ui-ux-specification.md).

## 7. Tools we use

| Part | Tools | What they are |
|---|---|---|
| Language | Python 3.12, `uv` | `uv` installs and runs Python and its libraries |
| Training | PyTorch, timm, DINOv2-small, Optuna | PyTorch trains models; timm gives ready-made ones; Optuna tunes settings |
| Seeing | YOLO-World, OpenCV YuNet + SFace | A ready-made object detector; ready-made face models |
| Voice | faster-whisper, a cloud language model, Ollama | Speech to text on the laptop; the cloud AI picks commands; Ollama runs a small AI locally as a backup |
| Cloud | A cloud language model and vision model | Used only on request; which company is chosen by a quick test |
| Laptop app | FastAPI, WebSockets, SQLite | A web server; a live connection to the phone; a small database file |
| Pages | Next.js; Streamlit for experiments | Builds the three web pages; Streamlit is a quick app for trying experiments |
| Quality | ruff, pytest, gitleaks, GitHub Actions | Style checks, tests, a secret scanner, and automatic checks on every pull request |

Why each was chosen: [decision records](adr/README.md). Still open: **which cloud company** (quick test "Cloud provider") and **where training runs**: laptop, a free cloud GPU or a lab machine ([Decision 11](adr/0011-training-compute.md)), decided after the first timing test.

## 8. Rules everyone follows

- **Privacy:** only people who agree are recognised; strangers stay "unknown"; "forget" deletes everything; the cloud gets only command text and face-blurred pictures when asked; the API key (the password for the cloud service) lives in a `.env` file, never in git; no face, voice, recording or dataset is ever put in git. Details: [threat model and privacy assessment](19-security-privacy-threat-model-dpia.md).
- **Honest experiments:** fixed data splits; test data used once; every number can be reproduced (settings file, random seed, code version); always say what is pretrained and what we trained; report failures too.
- **A wrong name is worse than no name:** when unsure, the glasses say "not sure".
- **Write plain:** short sentences, names instead of codes, every new term explained.
- **How we build:** each task goes through spec-kit (see below), tests are written first, one pull request per task, and `make check` and `make security` must pass before pushing. Full rules: [AGENTS.md](../../AGENTS.md), [RULES.md](../../RULES.md).

**Spec-kit** is the step-by-step workflow we use with Claude Code: write what the task must do (spec), how it will be built (plan), the list of small steps (tasks), then the code. A **pull request** is a proposed change that others review before it joins the main code.

## 9. Schedule

The dates assume course week 3 starts on 2026-11-30; they change once the semester calendar is confirmed. Full plan and timeline chart: [project plan](21-project-management-plan.md).

| Milestone | Week | What is handed in |
|---|---|---|
| Proposal | 3 | The [course proposal](../proposal.md) |
| Docs approved | 3–4 | This documentation set reviewed and merged |
| Data ready | 6 | Datasets, splits, preprocessing report |
| Training ladder done | 11 | Every rung trained, with its settings file |
| Evaluation done | 12 | Result tables and charts |
| Report and demo | 13 | Final report, live demo, backup video |

**Build order:**
1. Move the earlier prototype into this repository.
2. Training ladder.
3. Sightings, reminders and forget.
4. Faces.
5. Voice, and ask about what I see.
6. Did I do it today?
7. Screens and headset polish.

If we run late, features are dropped from the end of this list. The training ladder is never cut.

**First: six quick tests.** Short, throwaway experiments that check the plan can work before we build it ([feasibility study](03-feasibility-study.md)):

| Quick test | Question |
|---|---|
| Training time | How long does one rung take to train? |
| Live speed | Can the laptop handle 4 pictures a second? |
| Phone streaming | Does the phone stream to the laptop from inside the VR box? |
| Lookalike difficulty | Are our lookalikes hard enough that training visibly helps? |
| Voice fallback | Do the simple backup rules understand every demo phrase? |
| Cloud provider | Which cloud company is fast, affordable and has acceptable data terms? |

## 10. Team

Three areas, each with one owner: **ML** (training ladder and evaluation), **the brain** (the laptop app: faces, sightings, reminders, voice, cloud), and **screens, headset and report**. The draft split and workload are in the [project plan §5–6](21-project-management-plan.md#5-who-does-what). The final split is still being agreed. The step-by-step build plan, split among four workers with phases and checklists, is the [implementation plan](../implementation-plan.md).

## 11. All documents

| # | Document | Read it for |
|---|---|---|
| — | [design.md](../design.md) | The approved design (the source of truth) |
| — | [proposal.md](../proposal.md) | The course proposal |
| — | [Implementation plan](../implementation-plan.md) | Step by step: who builds what, in which order, and how |
| 00 | [Project charter](00-project-charter.md) | Goals, scope, what success means |
| 01 | [Glossary](01-glossary.md) | Every term explained |
| 02 | [Stakeholders and personas](02-stakeholders-personas-journeys.md) | Who it is for, with example users |
| 03 | [Feasibility study](03-feasibility-study.md) | Can we do it; the six quick tests |
| 04 | [Requirements](04-software-requirements-specification.md) | Everything the glasses must do, with tags |
| 05 | [Quality requirements](05-non-functional-requirements.md) | Speed, privacy, security and reliability targets |
| 06 | [Use cases and user stories](06-use-cases-and-user-stories.md) | Step-by-step scenarios |
| 07 | [Abuse cases](07-misuse-cases.md) | How the glasses could be misused, and the defences |
| 08 | [Traceability matrix](08-requirements-traceability-matrix.md) | Which design part and test covers each requirement |
| 09 | [Architecture](09-architecture.md) | The big picture, with diagrams |
| 10 | [Decision records](adr/README.md) | Why each main choice was made |
| 11 | [Design description](11-software-design-description.md) | Modules, classes and step-by-step flows |
| 12 | [Database design](12-data-design-erd.md) | What is stored, and what "forget" deletes |
| 13 | [API](13-api-specification.md) + [OpenAPI file](api/openapi.yaml) | How the pages talk to the laptop app |
| 14 | [Screens](14-ui-ux-specification.md) | Sketches of each page and the exact wording |
| 15 | [ML design](15-ml-system-design.md) | The training ladder in full |
| 16 | [Data plan](16-data-management-plan.md) + [datasheets](datasheets/README.md) | Recording, consent, storage, licences |
| 17 | [Evaluation protocol](17-experiment-and-evaluation-protocol.md) | Splits, scores, statistics |
| 18 | [Model cards](18-model-cards.md) | Each model and its limits |
| 19 | [Threat model and privacy assessment](19-security-privacy-threat-model-dpia.md) | Security and privacy risks |
| 20 | [Test plan](20-test-strategy-and-master-test-plan.md) | What gets tested and how |
| 21 | [Project plan](21-project-management-plan.md) | Tasks, schedule, who does what |
| 22 | [Risk list](22-risk-register.md) | What could go wrong, and the backup plan |
| 23 | [Quality plan](23-quality-assurance-plan.md) | Reviews, when a task counts as done |
| 24 | [Release plan](24-configuration-and-release-plan.md) | Branches, automatic checks, milestone releases |
| 25 | [Setup and headset build](25-development-environment.md) | Installing everything; building the glasses |
| 26 | [Demo plan](26-demo-and-acceptance-plan.md) | Demo script and the 14 demo checks |
| 27 | [Report outline](27-final-report-outline.md) | Report chapters, matched to the grading |
| 28 | [Diagram list](28-diagrams.md) | All 35 diagrams |

The full map, with what each team member should read first: [docs/README.md](../README.md).
