# 20 — Test Strategy and Master Test Plan

| Field | Value |
|---|---|
| Basis | ISO/IEC/IEEE 29119-3 test documentation (test policy/strategy, test plan, test design, test cases, test completion), tailored; Google ML Test Score |
| Related | [`../RULES.md`](../RULES.md) §2, [`17-experiment-and-evaluation-protocol.md`](17-experiment-and-evaluation-protocol.md), [`08-requirements-traceability-matrix.md`](08-requirements-traceability-matrix.md) |

## 1. Test policy (summary)

Tests come first and are seen to fail before the code (constitution II). No test is deleted, weakened or skipped to make a task pass. Tests never contain real faces, voices or videos of people and never call cloud models. Every requirement has a verification method (SRS column *Verify*) and an entry in the traceability matrix.

## 2. Scope

| In scope | Out of scope |
|---|---|
| Python package (`zen_glasses`): data, models, training loop, evaluation, perception, memory, reminders, assistant, API | Pretrained models' internal quality (evaluated, not unit-tested) |
| Web screens (`web/`): behaviour and rendering | Phone hardware, VR box optics |
| End-to-end pipeline on fake data | Large-scale load testing |
| System trials and evaluation (as evidence, [`17`](17-experiment-and-evaluation-protocol.md)) | Security penetration testing beyond the misuse set |

## 3. Test levels

| Level | What | Tools | Where it runs | Owner |
|---|---|---|---|---|
| L1 Unit | Pure functions and classes through their interfaces: filters, splits, samplers, losses, miners, metrics, bootstrap, gallery search, matching assignment, tracker, event rules, reminder engine, fallback parser, schemas | pytest | Local + CI | Module owner |
| L2 Component | A module with real collaborators and fakes at the edges: `MemoryStore` on a temp SQLite file, `PerceptionPipeline` with a fake detector/embedder, `Assistant` with a fake LLM | pytest, fixtures | Local + CI | Module owner |
| L3 Pipeline smoke | Whole training pipeline on fake data on CPU: data → train 1 epoch → evaluate → export | pytest marker `pipeline`, `make smoke` | Local + CI | Member 1 |
| L4 API / integration | FastAPI app with a test database and fake models: REST + WebSocket flows (enrol, remind, forget, voice with fake STT) | pytest + httpx + Starlette TestClient | Local + CI | Member 2 |
| L5 End-to-end (screens) | Headset/audience/memory pages against a brain with fake models | `e2e` framework (set up when screens exist; RULES §8) | Local (+ CI later) | Member 3 |
| L6 System trials | Live trials with real models and the headset | Scripts + trial sheets ([`17`](17-experiment-and-evaluation-protocol.md) §6) | Demo laptop | All |
| L7 Acceptance | Demo script and acceptance tests | [`26-demo-and-acceptance-plan.md`](26-demo-and-acceptance-plan.md) | Rehearsal room | Team lead |

## 4. ML-specific tests (from the ML Test Score)

| Test | Level | Example |
|---|---|---|
| Data schema checks | L1 | Every sample has a class and a session; images open; sizes ≥ 64 px |
| Split leakage | L1 | No class (SOP) or session (ours) in two splits; test fails naming the overlap |
| Sampler correctness | L1 | P×K batches contain P classes × K images |
| Loss sanity | L1 | Loss is 0 for perfectly separated toy embeddings, > 0 otherwise; gradients flow to trainable parts only |
| Frozen parts stay frozen | L1 | Parameters outside the trainable set unchanged after a step |
| Overfit one batch | L3 | Loss drops by ≥ 90% on a single fake batch in 50 steps |
| Metric correctness | L1 | Recall@K and MAP@R on hand-computed toy cases |
| Bootstrap determinism | L1 | Same seed → same CI |
| Reproducibility | L3 | Two runs with the same seed on CPU give identical metrics on fake data |
| Search guard | L1 | Launcher raises if a search config references the test split |
| Train/serve consistency | L2 | The brain's preprocessing equals the pipeline's for the same image (identical embedding) |
| Export gate | L2 | Export refuses a model worse than rung 1 on validation |
| Threshold calibration | L1 | On synthetic scores, the chosen threshold meets the precision constraint |

## 5. Test design techniques

- **Equivalence partitions and boundaries:** name length (0, 1, 60, 61), reminder text (0, 1, 280, 281), audio length (15 s, 15.1 s), upload sizes, area share (14.9%, 15%), durations (1.9 s, 2.0 s).
- **State transition testing:** reminder, enrolment, track and up-close state machines ([`11`](11-software-design-description.md) §7): every valid transition and key invalid ones.
- **Decision tables:** assistant path selection (LLM ok / timeout / invalid / down × fallback match / no match).
- **Use-case and Gherkin scenarios:** US-01…US-14 ([`06`](06-use-cases-and-user-stories.md)) become L4/L5 tests.
- **Misuse cases:** MU-01…MU-11 ([`07`](07-misuse-cases.md)) become negative tests.

## 6. Test data

| Data | Source | Notes |
|---|---|---|
| Fake images and videos | `scripts/make_fake_data.py` | Synthetic shapes/colours; layout identical to real data |
| Toy embeddings | Generated in tests | Known geometry for metric tests |
| Face fixtures | **Synthetic only** (generated or drawn); never real faces | Face model is faked in L1–L4 |
| Audio fixtures | Text-to-speech generated or silence; never a person's voice | STT faked in L1–L4 |
| Command set | `datasets/voice/commands.csv` text (committed) | Expected tools and args |
| Seeded memory DB | Factory functions | For query performance (NFR-PERF-008) |

## 7. Test environment

| Environment | Spec |
|---|---|
| Local | Each member's laptop, `make check`, fake data |
| CI | GitHub Actions `ubuntu-latest`, Python 3.12 via uv, CPU only; jobs: secret scan, lint/format/tests, smoke (when added) |
| Demo/system | Demo laptop + headset phone on a private hotspot |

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
| Misuse cases with a negative test | 100% |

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
