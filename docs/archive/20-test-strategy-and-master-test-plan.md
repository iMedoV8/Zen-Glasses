# 20 — Test plan: what gets tested, and how

> **In short.** How we test everything: the test levels (from small **unit tests** of one function up to live trials and the demo checks), the special tests for machine learning (for example, a model must be able to memorise one batch), the test data (never real faces or voices), and when a task counts as tested. It follows ISO/IEC/IEEE 29119-3 and Google's ML Test Score.
>
> **Who reads it:** Everyone writing code (tests come first).

| Field | Value |
|---|---|
| Basis | ISO/IEC/IEEE 29119-3 test documentation (test policy/strategy, test plan, test design, test cases, test completion), tailored; Google ML Test Score |
| Related | [`../RULES.md`](../../RULES.md) §2, [`17-experiment-and-evaluation-protocol.md`](17-experiment-and-evaluation-protocol.md), [`08-requirements-traceability-matrix.md`](08-requirements-traceability-matrix.md) |

## 1. Test policy (summary)

Tests come first and are seen to fail before the code (constitution II). No test is deleted, weakened or skipped to make a task pass. Tests never contain real faces, voices or videos of people and never call cloud models. Every requirement says how it is checked (the *Checked by* column in the requirements) and an entry in the traceability matrix.

## 2. Scope

| In scope | Out of scope |
|---|---|
| Python package (`zen_glasses`): data, models, training loop, evaluation, perception, memory, reminders, assistant, API | Pretrained models' internal quality (evaluated, not unit-tested) |
| Web screens (`web/`): behaviour and rendering | Phone hardware, VR box optics |
| End-to-end pipeline on fake data | Large-scale load testing |
| System trials and evaluation (as evidence, [`17`](17-experiment-and-evaluation-protocol.md)) | Security penetration testing beyond the abuse set |

## 3. Test levels

| Level | What | Tools | Where it runs | Owner |
|---|---|---|---|---|
| Unit | Pure functions and classes through their interfaces: filters, splits, samplers, losses, miners, metrics, bootstrap, gallery search, matching assignment, tracker, event rules, reminder engine, fallback parser, schemas, face blur before upload, cloud request allow-list | pytest | Local + CI | Module owner |
| Component | A module with real collaborators and fakes at the edges: `MemoryStore` on a temp SQLite file, `PerceptionPipeline` with a fake detector/embedder, `Assistant` with a fake cloud provider and a fake Ollama, `AskService` with a fake vision model that records exactly what it was sent | pytest, fixtures | Local + CI | Module owner |
| Pipeline smoke | Whole training pipeline on fake data on CPU: data → train 1 epoch → evaluate → export | pytest marker `pipeline`, `make smoke` | Local + CI | Member 1 |
| API / integration | FastAPI app with a test database and fake models: REST + WebSocket flows (enrol, remind, forget, voice with fake STT, ask with the cloud off / no key / timeout / rate limit) | pytest + httpx + Starlette TestClient | Local + CI | Member 2 |
| End-to-end (screens) | Headset/audience/memory pages against a brain with fake models | `e2e` framework (set up when screens exist; RULES §8) | Local (+ CI later) | Member 3 |
| System trials | Live trials with real models and the headset | Scripts + trial sheets ([`17`](17-experiment-and-evaluation-protocol.md) §6) | Demo laptop | All |
| Acceptance | Demo script and acceptance tests | [`26-demo-and-acceptance-plan.md`](26-demo-and-acceptance-plan.md) | Rehearsal room | Team lead |

## 4. ML-specific tests (from the ML Test Score)

| Test | Level | Example |
|---|---|---|
| Data schema checks | unit | Every sample has a class and a session; images open; sizes ≥ 64 px |
| Split leakage | unit | No class (SOP) or session (ours) in two splits; test fails naming the overlap |
| Sampler correctness | unit | P×K batches contain P classes × K images |
| Loss sanity | unit | Loss is 0 for perfectly separated toy embeddings, > 0 otherwise; gradients flow to trainable parts only |
| Frozen parts stay frozen | unit | Parameters outside the trainable set unchanged after a step |
| Overfit one batch | pipeline quick test | Loss drops by ≥ 90% on a single fake batch in 50 steps |
| Metric correctness | unit | Recall@K and MAP@R on hand-computed toy cases |
| Bootstrap determinism | unit | Same seed → same CI |
| Reproducibility | pipeline quick test | Two runs with the same seed on CPU give identical metrics on fake data |
| Search guard | unit | Launcher raises if a search config references the test split |
| Train/serve consistency | component | The brain's preprocessing equals the pipeline's for the same image (identical embedding) |
| Export gate | component | Export refuses a model worse than rung 1 on validation |
| Threshold calibration | unit | On synthetic scores, the chosen threshold meets the precision constraint |

## 5. Test design techniques

- **Equivalence partitions and boundaries:** name length (0, 1, 60, 61), reminder text (0, 1, 280, 281), audio length (15 s, 15.1 s), upload sizes, area share (14.9%, 15%), durations (1.9 s, 2.0 s).
- **State transition testing:** reminder, enrolment, track and up-close state machines ([`11`](11-software-design-description.md) §7): every valid transition and key invalid ones.
- **Decision tables:** assistant path selection (cloud LLM ok / off / timeout / invalid × Ollama ok / down × fallback match / no match); ask path (cloud on / off × key present / missing × face detection ok / failed × answer in time / timeout × within / over the rate limit).
- **Use-case and Gherkin scenarios:** all user stories ([`06`](06-use-cases-and-user-stories.md)) become API/end-to-end tests.
- **Abuse cases:** all abuse cases ([`07`](07-misuse-cases.md)) become negative tests.
- **What was sent:** the fake cloud provider records every request; tests assert that no request contains audio, an unblurred face region, memory data or the API key, and that nothing is sent when `cloud_enabled` is off (`privacy-stays-on-laptop`, `ask-blur-faces`, `ask-no-send-if-unsure`, `ask-one-frame`).

## 6. Test data

| Data | Source | Notes |
|---|---|---|
| Fake images and videos | `scripts/make_fake_data.py` | Synthetic shapes/colours; layout identical to real data |
| Toy embeddings | Generated in tests | Known geometry for metric tests |
| Face fixtures | **Synthetic only** (generated or drawn); never real faces | Face model is faked in L1–API |
| Audio fixtures | Text-to-speech generated or silence; never a person's voice | STT faked in L1–API |
| Command set | `datasets/voice/commands.csv` text (committed) | Expected tools and args |
| Seeded memory DB | Factory functions | For query performance (`speed-memory-answer`) |
| Fake cloud provider | Test double in `tests/` | Canned answers, scripted timeouts and errors; records every request. Automated tests never call a real cloud model (RULES §2) |
| Ask question set | `datasets/ask/questions.csv` (committed text; images taken in trials, not committed if a person is in them) | ~30 questions for the system trial (`ask-question`) |

## 7. Test environment

| Environment | Spec |
|---|---|
| Local | Each member's laptop, `make check`, fake data |
| CI | GitHub Actions `ubuntu-latest`, Python 3.12 via uv, CPU only; jobs: secret scan, lint/format/tests, smoke (when added) |
| Demo/system | Demo laptop + headset phone on a private hotspot; one run with internet (cloud on) and one without (fallbacks) |

## 8. Entry and exit criteria

| Stage | Entry | Exit |
|---|---|---|
| Task implementation | Spec, plan, tasks approved; `/speckit-analyze` clean | All task tests pass; local gate green |
| Pull request | Local gate green | CI green; review on standards and spec axes |
| Milestone week 6 | Data pipeline merged | Leakage test passes; preprocessing report done |
| Milestone week 11 | Ladder code merged | Every rung has a run with metadata; smoke test green |
| Milestone week 12 | Evaluation scripts merged | All tables in [`17`](17-experiment-and-evaluation-protocol.md) filled |
| Demo | All features merged | Acceptance tests pass in 2 consecutive rehearsals |

## 9. Coverage targets

| Area | Target |
|---|---|
| Line coverage of `memory`, `assistant`, `reminders`, `data.splits`, `evaluate` | ≥ 85% |
| Line coverage overall (excluding wrappers of pretrained models) | ≥ 70% |
| Requirements with at least one test or demonstration | 100% of Must, ≥ 90% of Should |
| Abuse cases with a negative test | 100% |

Coverage is a guide, not a goal; a requirement without a meaningful test is a gap regardless of the percentage.

## 10. Defect management

- Defects are GitHub issues with the bug template; severity: S1 blocks demo/grade, S2 feature broken, S3 minor.
- Every fix starts with a failing reproduction and a regression test (AGENTS.md working principles; `diagnosing-bugs` skill).
- S1 defects stop feature work until fixed.

## 11. Roles

| Role | Person |
|---|---|
| Test manager | Team lead (Member 1) |
| Unit/component tests | Each module owner |
| API tests | Member 2 |
| E2E and usability tests | Member 3 |
| System trials | All, supervised by Member 1 |

## 12. Test deliverables

Test code in `tests/`; CI logs; `results/system_trials_*.csv`; usability notes; test completion report (short section in the final report: what was tested, results, open defects, not tested).

## 13. Test completion report (template)

| Item | Content |
|---|---|
| Summary | Levels run, pass/fail counts |
| Requirements coverage | From the traceability matrix |
| Deviations | Tests not run, with reasons |
| Open defects | By severity |
| Residual risk | What is untested and why it is acceptable |
