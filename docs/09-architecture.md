# 09 — Architecture Documentation (arc42 + C4)

| Field | Value |
|---|---|
| Basis | arc42 template (12 sections), C4 model diagrams, ADRs in [`adr/`](adr/) |
| Version | 1.0 (draft) |
| Requirements | [`04`](04-software-requirements-specification.md), [`05`](05-non-functional-requirements.md) |
| Detailed design | [`11-software-design-description.md`](11-software-design-description.md) |

## 1. Introduction and goals

### 1.1 Requirements overview

Zen Glasses recognises the wearer's exact items among lookalikes with a model the team trains, remembers sightings, enrols items and consenting people, fires reminders on sight, and answers voice and typed commands, all on one laptop and one phone. A separate offline pipeline prepares data and trains the training ladder. Full list: [`04`](04-software-requirements-specification.md).

### 1.2 Quality goals

| Priority | Quality goal | Scenario | NFR |
|---|---|---|---|
| 1 | Honest, reproducible ML | A grader reruns a rung and gets the same numbers | NFR-REPRO-001…005 |
| 2 | Privacy | No frame, face or voice leaves the laptop; strangers are never stored | NFR-PRIV-001…008 |
| 3 | Live responsiveness | ≥ 4 FPS; reminder < 1.5 s | NFR-PERF-001…002 |
| 4 | Demo reliability | The script runs twice in a row; every feature has a fallback | NFR-REL-001…005 |
| 5 | Maintainability for a mixed-skill team | Small deep modules, tested through their interfaces | NFR-MAIN-001…005 |

### 1.3 Stakeholders

See [`02-stakeholders-personas-journeys.md`](02-stakeholders-personas-journeys.md). Architecture-relevant expectations: the instructor wants a clear split between trained and pretrained parts; teammates want independent work areas (training, brain, screens).

## 2. Architecture constraints

| Constraint | Kind | Consequence |
|---|---|---|
| All processing on the laptop (privacy) | Organisational / legal | No cloud APIs at runtime ([ADR-0004](adr/0004-local-only-processing.md)) |
| Phone browser, no native app | Technical | Web screens over HTTPS; stereo view in HTML ([ADR-0012](adr/0012-phone-browser-headset.md)) |
| Python ML ecosystem | Technical | Brain and pipeline in Python 3.12 ([ADR-0010](adr/0010-python-tooling.md)) |
| Public dataset for training | Course rule | SOP as the main training set ([ADR-0003](adr/0003-stanford-online-products.md)) |
| Three students, fixed weeks | Organisational | Monolithic brain, SQLite, no microservices |
| Spec-kit workflow, tests first | Organisational | Every component designed for testing on fake data |

## 3. Context and scope

### 3.1 Business context (C4 level 1)

```mermaid
flowchart TB
    wearer([Wearer]):::person
    presenter([Presenter / TA]):::person
    enrolled([Enrolled person]):::person
    engineer([ML engineer]):::person

    zg[Zen Glasses<br/>headset + brain + screens]:::system

    datasets[(Public datasets<br/>SOP, LFW)]:::ext
    hubs[(Model sources<br/>DINOv2, YOLO-World,<br/>OpenCV zoo, Whisper, Ollama)]:::ext

    wearer -->|looks, speaks, taps| zg
    zg -->|glass cards, speech| wearer
    presenter -->|switch model, upload video| zg
    enrolled -.->|appears in view, gives consent| zg
    engineer -->|prepares data, trains ladder| zg
    zg -.->|one-time download, offline after| datasets
    zg -.->|one-time download, offline after| hubs

    classDef person fill:#dbeafe,stroke:#1e40af
    classDef system fill:#1e3a8a,color:#fff,stroke:#1e3a8a
    classDef ext fill:#f3f4f6,stroke:#6b7280
```

### 3.2 Technical context

| Channel | From → to | Protocol | Data |
|---|---|---|---|
| Frames | Headset → brain | WSS `/ws/glasses` | JPEG frames ~640 px, ≤ 4 per second |
| Labels and events | Brain → headset, audience | WSS | Detections, reminders, assistant replies |
| Audio | Headset/memory view → brain | HTTPS multipart | ≤ 15 s audio, deleted after transcription |
| Commands, memory, settings | Views → brain | HTTPS REST (JSON) | See [`13-api-specification.md`](13-api-specification.md) |
| Tool calling | Brain → Ollama | HTTP on `localhost` | Text only |
| Model artefacts | Training pipeline → brain | Files in `artifacts/` | Weights, threshold, gallery |

## 4. Solution strategy

| Goal | Approach | Decision |
|---|---|---|
| Recognise one specific item among lookalikes, add new items without retraining | Deep metric learning: an embedding model + nearest-neighbour gallery | [ADR-0001](adr/0001-metric-learning.md) |
| Strong start with little data | Pretrained DINOv2-small backbone, partial fine-tuning | [ADR-0002](adr/0002-dinov2-backbone.md) |
| Course-compliant training data | SOP + our released Zen Lookalikes | [ADR-0003](adr/0003-stanford-online-products.md) |
| Privacy | Everything local; store little; forget = delete | [ADR-0004](adr/0004-local-only-processing.md) |
| Responsive live loop | One FastAPI process, WebSocket with one frame in flight | [ADR-0005](adr/0005-fastapi-websocket-backpressure.md) |
| Vision-style screens | Next.js pages on the phone and projector | [ADR-0006](adr/0006-nextjs-screens.md) |
| Simple durable memory | SQLite with foreign-key cascades | [ADR-0007](adr/0007-sqlite-memory.md) |
| Robust commands | Local LLM tool calling + fixed-command fallback | [ADR-0008](adr/0008-llm-with-fallback.md) |
| Keep scope | Cut hand tracking; up-close rule instead | [ADR-0009](adr/0009-cut-hand-tracking.md) |
| Team tooling | uv, ruff, pytest, GitHub Actions | [ADR-0010](adr/0010-python-tooling.md) |
| Fit training into the budget | Training compute choice | [ADR-0011](adr/0011-training-compute.md) (proposed) |
| No app install | Phone browser in a VR box | [ADR-0012](adr/0012-phone-browser-headset.md) |

## 5. Building block view

### 5.1 Containers (C4 level 2)

```mermaid
flowchart TB
    subgraph phone[Phone in VR box]
        hv[Headset view<br/>Next.js page /headset<br/>camera, stereo render, push-to-talk]
    end
    subgraph laptop[Laptop]
        web[Web server<br/>Next.js: /headset /audience /memory]
        brain[Brain<br/>FastAPI + Uvicorn<br/>perception, memory, reminders, assistant]
        db[(SQLite<br/>zen.db)]
        files[(Snapshots and examples<br/>data/)]
        ollama[Ollama<br/>local LLM]
        art[(Model artefacts<br/>artifacts/)]
        lab[Lab app<br/>Streamlit]
        pipe[Training pipeline<br/>Python CLI]
        ds[(Datasets and runs<br/>datasets/, runs/)]
    end
    proj[Audience view<br/>projector browser]

    hv <-->|WSS frames / labels| brain
    hv -->|HTTPS pages| web
    proj <-->|WSS + HTTPS| brain
    brain --> db
    brain --> files
    brain -->|HTTP localhost| ollama
    brain -->|loads| art
    pipe --> ds
    pipe -->|exports| art
    lab --> ds
```

| Container | Technology | Responsibility | Owner |
|---|---|---|---|
| Headset view | Next.js page in mobile browser | Camera capture, frame sending, stereo rendering of glass cards, push-to-talk, speech output | Member 3 |
| Audience view | Next.js page | Mirror, metrics, log, model switch | Member 3 |
| Memory view | Next.js page | Entities, sightings, reminders, forget, video upload | Member 3 |
| Brain | Python, FastAPI, Uvicorn | All runtime AI and memory logic | Member 2 (perception, memory), Member 1 (object model) |
| SQLite | SQLite 3 | Memory database | Member 2 |
| Ollama | Ollama + small model | Tool calling | Member 2 |
| Training pipeline | Python CLI (`python -m zen_glasses.train …`) | Data preparation, ladder, evaluation, export | Member 1 |
| Lab app | Streamlit | Experiments, animation, video search during development | Member 1 |

### 5.2 Components of the brain (C4 level 3)

```mermaid
flowchart LR
    ws[api.ws<br/>WebSocket hub] --> pipe[perception.pipeline<br/>per-frame orchestration]
    rest[api.rest<br/>REST routers] --> mem
    rest --> asst
    pipe --> det[perception.detector<br/>YOLO-World]
    pipe --> obj[perception.object_matcher<br/>our embedding model + gallery]
    pipe --> face[perception.faces<br/>YuNet + SFace + gallery]
    pipe --> trk[perception.tracker<br/>IoU tracking, smoothing]
    pipe --> ev[memory.events<br/>sightings, up-close]
    ev --> mem[memory.store<br/>SQLite repository]
    ev --> rem[reminders.engine]
    rem --> mem
    asst[assistant.service<br/>LLM + fallback] --> cmds[assistant.commands<br/>fixed command set]
    cmds --> mem
    cmds --> enr[enrolment.service]
    enr --> obj
    enr --> face
    stt[assistant.speech<br/>faster-whisper] --> asst
    rest --> stt
    vid[video.search] --> pipe
```

Component responsibilities, interfaces and classes are detailed in [`11-software-design-description.md`](11-software-design-description.md).

### 5.3 Training pipeline components

| Component | Responsibility |
|---|---|
| `data.sop` | Download, verify, split SOP; write split ID files |
| `data.videos` | Frames → crops → blur/duplicate filters → session splits |
| `data.datasets` | PyTorch datasets and P×K samplers |
| `models.backbones` | ResNet-18, DINOv2-small, LoRA wrapping |
| `models.losses` | Contrastive, triplet, multi-similarity, ArcFace, SupCon; miners |
| `train.runner` | Config-driven training, early stopping, checkpoints, run metadata |
| `train.search` | Optuna studies on validation folds |
| `evaluate.retrieval` | Recall@K, MAP@R, bootstrap CIs, result tables |
| `evaluate.calibrate` | Threshold calibration on validation |
| `export` | Writes `artifacts/<model>/` for the brain |

## 6. Runtime view

### 6.1 Frame → recognition → reminder

```mermaid
sequenceDiagram
    autonumber
    participant H as Headset view
    participant W as api.ws
    participant P as perception.pipeline
    participant M as memory.events
    participant R as reminders.engine
    H->>W: frame (jpeg, frame_id)
    W->>P: process(frame)
    P->>P: detect objects and faces, embed, match, track
    P-->>W: detections
    W-->>H: detections (labels, boxes)
    P->>M: confident tracks
    M->>M: log sighting (≤ 1 per 10 s per entity)
    M->>R: entity seen for ≥ 1 s
    R-->>W: reminder fired
    W-->>H: reminder card + speak
    Note over H,W: next frame is sent only after detections arrive (backpressure)
```

Other runtime scenarios (enrolment, voice command with fallback, forget, video search) are in [`11-software-design-description.md`](11-software-design-description.md) §6.

## 7. Deployment view

```mermaid
flowchart LR
    subgraph wifi[Private Wi-Fi or laptop hotspot]
        subgraph phoneNode[Phone]
            browser1[Chrome / Safari<br/>/headset]
        end
        subgraph laptopNode[Laptop · macOS Apple Silicon]
            uv[uv venv · Python 3.12]
            fastapi[Uvicorn :8000 HTTPS]
            next[Next.js :3000 HTTPS]
            oll[Ollama :11434 localhost]
            sqlite[(data/zen.db)]
        end
        subgraph projNode[Projector laptop or same laptop]
            browser2[Browser /audience]
        end
    end
    browser1 -- WSS/HTTPS --> fastapi
    browser1 -- HTTPS --> next
    browser2 -- WSS/HTTPS --> fastapi
    fastapi --> oll
    fastapi --> sqlite
```

Training runs on the compute chosen in [ADR-0011](adr/0011-training-compute.md); only the exported artefacts are copied to the demo laptop.

| Environment | Purpose | Notes |
|---|---|---|
| Development | Each member's laptop | Fake data; laptop webcam |
| CI | GitHub Actions Linux | Lint, tests, fake-data smoke test (CPU) |
| Training | Laptop MPS or chosen GPU | Public and object-only data |
| Demo | Team lead's laptop + headset phone | Private hotspot; models cached; offline |

## 8. Cross-cutting concepts

| Concept | Approach |
|---|---|
| Domain model | Entity (person/item) → examples, sightings, up-close events, reminders ([`12`](12-data-design-erd.md)) |
| Confidence and honesty | Every match has a score; below threshold → no name; wording "last seen" / "seen held up close" |
| Configuration | YAML in `configs/` for training; `config/app.yaml` + environment variables for the brain |
| Model registry | `artifacts/<name>/` holds weights, threshold, gallery, model card link; the brain loads by name |
| Error handling | Uniform error JSON; the live loop never crashes on a bad frame (logged and skipped) |
| Logging | Structured logs with event names and entity IDs; no transcripts, embeddings or images (NFR-PRIV-005) |
| Security | HTTPS/WSS, pairing code, origin check, input validation, generated file names |
| Testing | Unit tests per module through interfaces; fake-data smoke test; API tests with a test database |
| Time | Stored in UTC; displayed in local time; "today" = since local midnight |
| Concurrency | One asyncio event loop; model inference in a thread pool; one frame in flight per client |

## 9. Architecture decisions

See [`adr/README.md`](adr/README.md) for the index of ADR-0001…0012.

## 10. Quality requirements

Quality tree and scenarios: [`05-non-functional-requirements.md`](05-non-functional-requirements.md) §10.

## 11. Risks and technical debt

| Risk / debt | Impact | Mitigation |
|---|---|---|
| Single process does perception and API | A slow model stalls the loop | Thread pool, backpressure, FPS metric |
| SQLite single writer | Contention under bursts | Writes batched by `memory.events`; WAL mode |
| Two JS/Python stacks | More setup for the team | Next.js only for screens; all logic in Python |
| Pretrained components may change upstream | Unreproducible demo | Pin versions and checksums |
| Self-signed HTTPS on phones | Browser warnings | Development certificate installed on the phone; documented in [`25`](25-development-environment.md) |

Full register: [`22-risk-register.md`](22-risk-register.md).

## 12. Glossary

See [`01-glossary.md`](01-glossary.md).
