# 05 — Non-Functional Requirements

| Field | Value |
|---|---|
| Basis | ISO/IEC 25010 product quality model (tailored); ISO/IEC/IEEE 29148 for statement form |
| Version | 1.0 (draft) |
| Related | [`04-software-requirements-specification.md`](04-software-requirements-specification.md), [`../RULES.md`](../RULES.md) §3–§5 |

Every target below is **proposed and not measured** unless a measured value is given. A task that touches a target reports the number before and after (RULES §5). Reference machine: the team's Apple Silicon laptop; reference phone: the headset phone.

## 1. Performance efficiency (NFR-PERF)

| ID | Requirement | Target | Measured by | Pri |
|---|---|---|---|---|
| NFR-PERF-001 | Frames processed per second by the brain in the live view (detector + embeddings + faces + rules) | ≥ 4 FPS median at 640 px | Benchmark script over a recorded clip; audience metrics | M |
| NFR-PERF-002 | Trigger latency: entity enters view → reminder card shown | < 1.5 s median (includes the 1 s confirmation window) | Timed trials, 20 runs | M |
| NFR-PERF-003 | Spoken command (end of speech) → reply shown | < 3 s median with the language model; < 1.5 s on the fallback path | Timed trials over the voice set | M |
| NFR-PERF-004 | Frame round trip phone → brain → labels | < 400 ms median on the local Wi-Fi | WebSocket timestamps | S |
| NFR-PERF-005 | Enrolment duration | ≤ 10 s, about 10 frames | Timed trials | M |
| NFR-PERF-006 | Training time of one ladder rung (single configuration) | ≤ 3 h on the chosen compute | Run logs | S |
| NFR-PERF-007 | Brain memory use with all models loaded | ≤ 6 GB | Activity monitor during the demo script | S |
| NFR-PERF-008 | Memory query response (where/who/did) | < 200 ms with 10,000 sightings | API test with seeded database | S |

## 2. Privacy (NFR-PRIV)

| ID | Requirement | Verification | Pri |
|---|---|---|---|
| NFR-PRIV-001 | Camera frames, audio, face embeddings and memory data shall be processed and stored only on the laptop and phone; no request to an external host shall carry them. | Inspection of code paths; network capture during the demo script | M |
| NFR-PRIV-002 | Only people with a consent record shall be enrolled or named. | Test FR-FAC-003; inspection | M |
| NFR-PRIV-003 | No continuous video shall be stored; snapshots only at sightings and events, ≤ 640 px. | Test; inspection of storage | M |
| NFR-PRIV-004 | Audio shall not be persisted after transcription. | Test FR-VOI-008 | M |
| NFR-PRIV-005 | Logs shall not contain transcripts of private speech, face embeddings, or snapshots; they may contain command names and entity IDs. | Log review checklist | M |
| NFR-PRIV-006 | No face, voice or video of a person shall be committed to the repository. | `tests/test_repo_hygiene.py`; review | M |
| NFR-PRIV-007 | Deletion ("forget") shall leave no record or file of the entity. | Test FR-FGT-002 scanning DB and files | M |
| NFR-PRIV-008 | Retention of sightings shall default to 7 days. | Test FR-FGT-005 | S |

## 3. Security (NFR-SEC)

| ID | Requirement | Verification | Pri |
|---|---|---|---|
| NFR-SEC-001 | The brain shall serve HTTPS/WSS only and bind to the local network interface; it shall reject cross-origin requests from origins other than its own pages. | Config inspection; test | M |
| NFR-SEC-002 | A pairing code shown on the laptop shall be required to connect a phone or audience view. | Test | S |
| NFR-SEC-003 | Text from speech recognition, the language model or uploaded files shall be treated as data: it can only select a command from the fixed set with validated arguments. | Tests with hostile phrases (misuse cases) | M |
| NFR-SEC-004 | Uploaded videos and frames shall be size- and type-checked (≤ 200 MB, MP4/MOV; JPEG frames ≤ 2 MB) and decoded in a way that cannot write outside the data folder. | Tests | M |
| NFR-SEC-005 | Pretrained model and dataset files shall be downloaded only from their official sources and their checksums recorded and checked once pinned. | Inspection; test | S |
| NFR-SEC-006 | No secret shall be stored in the repository; the secret scan shall pass on every pull request. | CI `gitleaks` | M |
| NFR-SEC-007 | File paths derived from user input (names) shall never be used directly; snapshot files are named by generated IDs. | Test | M |

## 4. Reliability (NFR-REL)

| ID | Requirement | Target | Pri |
|---|---|---|---|
| NFR-REL-001 | The demo script shall run end to end twice in a row without restart. | 2/2 rehearsals | M |
| NFR-REL-002 | If the language model fails, commands shall still work through the fallback. | 100% of demo phrases | M |
| NFR-REL-003 | If the phone disconnects, it shall reconnect automatically within 5 s of the network returning, without losing memory data. | Test | S |
| NFR-REL-004 | Database writes shall be atomic; a crash shall not leave half-deleted entities. | Test with injected failure | M |
| NFR-REL-005 | The brain shall start in under 60 s with all models cached and report readiness per model. | Measured | S |

## 5. Usability (NFR-USE)

| ID | Requirement | Target | Pri |
|---|---|---|---|
| NFR-USE-001 | Glass card text shall be readable in the VR box. | ≥ 28 px equivalent per eye; checked by two wearers | M |
| NFR-USE-002 | A first-time wearer shall complete "where are my keys?" without help after a 1-minute explanation. | 3 of 3 test users | S |
| NFR-USE-003 | Every voice reply shall also appear as text. | Inspection | M |
| NFR-USE-004 | Wearing sessions shall be limited to short periods; the headset view shall show a reminder to take it off after 10 minutes. | Inspection | C |
| NFR-USE-005 | The audience view shall let a TA tell which parts are trained by us and which are pretrained. | Labels present on every model output | M |

## 6. Reproducibility of experiments (NFR-REPRO)

| ID | Requirement | Verification | Pri |
|---|---|---|---|
| NFR-REPRO-001 | Every training or evaluation run shall be started from a config file in `configs/` and record its config, seed(s), commit hash, package versions and data split IDs next to its outputs. | Test of the run launcher; inspection | M |
| NFR-REPRO-002 | Re-running a rung with the same config and seed on the same machine shall reproduce Recall@1 within ±0.5 percentage points. | Measured once per rung | S |
| NFR-REPRO-003 | Test sets shall be used only for final evaluation; search and early stopping use validation data. | Code inspection; the launcher refuses `split=test` in search mode (test) | M |
| NFR-REPRO-004 | Splits shall be generated once, saved as ID lists and reused by every run. | Test | M |
| NFR-REPRO-005 | Every number in the report shall be traceable to a file in `results/` and the run that produced it. | Report review checklist | M |

## 7. Maintainability (NFR-MAIN)

| ID | Requirement | Verification | Pri |
|---|---|---|---|
| NFR-MAIN-001 | Code shall pass `ruff check` and `ruff format --check` with the repository settings. | CI | M |
| NFR-MAIN-002 | Each module shall expose a small interface and be tested through it (deep modules). | Review | S |
| NFR-MAIN-003 | Every merged change shall have tests for its behaviour; the fake-data smoke test shall pass. | CI | M |
| NFR-MAIN-004 | Configuration (thresholds, intervals, paths) shall live in config files, not in code. | Review | S |
| NFR-MAIN-005 | Public functions shall have type hints. | Review | S |

## 8. Portability (NFR-PORT)

| ID | Requirement | Target | Pri |
|---|---|---|---|
| NFR-PORT-001 | The brain shall run on macOS (Apple Silicon) and Linux; Windows is best effort. | macOS + Linux CI | S |
| NFR-PORT-002 | The headset view shall work in current Chrome for Android and Safari for iOS. | Manual check on two phones | M |
| NFR-PORT-003 | Training shall run on CUDA, MPS or CPU by configuration. | Smoke test on CPU in CI | M |

## 9. Compatibility and constraints

- Local network only; no internet needed after models are cached.
- Python 3.11–3.12 (`pyproject.toml`).
- Licences of all dependencies, models and datasets compatible with course use and recorded in [`16-data-management-plan.md`](16-data-management-plan.md) and [`18-model-cards.md`](18-model-cards.md).

## 10. Quality attribute scenarios

| Scenario | Source | Stimulus | Response | Measure |
|---|---|---|---|---|
| Q1 Lookalike demo | TA | Picks own bottle among 4 | Only that bottle labelled | Correct in ≥ 8 of 10 trials (target) |
| Q2 Language model down | Ollama stopped | "Where are my keys?" | Fallback answers | Reply < 1.5 s |
| Q3 Stranger in view | Bystander walks past | Face detected | Shown "unknown" or nothing; nothing stored | 0 records |
| Q4 Forget | Wearer | "Forget Omar" + yes | Label gone next frame; data removed | 0 rows, 0 files |
| Q5 Reproduce a result | Grader | Runs rung 4 config | Same Recall@1 | within ±0.5 pp |
| Q6 Network drop | Wi-Fi blip | Phone loses connection | Auto-reconnect | < 5 s after network returns |
