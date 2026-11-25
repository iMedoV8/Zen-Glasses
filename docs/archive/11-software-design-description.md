# 11 — Design description: modules, classes and flows

> **In short.** One level below the architecture: the folders and Python modules we will write, what each one offers (its interface), class diagrams, step-by-step **sequence diagrams** for each feature (who calls whom, in what order), **state diagrams** (the stages a reminder or enrolment goes through), and the main algorithms. It follows IEEE 1016, a standard for design documents.
>
> **Who reads it:** Whoever builds a module; reviewers checking that code matches the design.

| Field | Value |
|---|---|
| Basis | IEEE 1016-2009 design viewpoints (context, composition, interface, structure, interaction, state dynamics, algorithm, resource), tailored |
| Version | 1.0 (draft) |
| Architecture | [`09-architecture.md`](09-architecture.md) |
| Data | [`12-data-design-erd.md`](12-data-design-erd.md) · API: [`13-api-specification.md`](13-api-specification.md) |

The package layout below is **proposed**; the first spec-kit task (moving the prototype) settles it. Names follow [`01-glossary.md`](01-glossary.md).

## 1. Design stakeholders and concerns

| Concern | Viewpoint answering it |
|---|---|
| Where does each requirement live in code? | Composition (§3), traceability ([`08`](08-requirements-traceability-matrix.md)) |
| How do modules talk, and what can I test? | Interface (§4) |
| What are the classes and data types? | Structure (§5) |
| What happens in each feature, step by step? | Interaction (§6) |
| What states do reminders, enrolments and tracks go through? | State dynamics (§7) |
| How are matching, thresholds and events computed? | Algorithm (§8) |
| Threads, memory, files, time limits | Resource (§9) |

## 2. Context viewpoint

See [`09-architecture.md`](09-architecture.md) §3. Two programs share one Python package: the **brain** (runtime) and the **pipeline** (offline data, training, evaluation, export).

## 3. Composition viewpoint

### 3.1 Repository layout (proposed)

```text
src/zen_glasses/
├── config.py               # typed settings (pydantic-settings) for the brain
├── common/                 # logging, ids, time, image utilities
├── data/                   # PIPELINE: datasets and preprocessing
│   ├── sop.py              # download, verify, split SOP
│   ├── videos.py           # frames -> crops -> filters
│   ├── filters.py          # blur (Laplacian), perceptual-hash dedup
│   ├── splits.py           # split files, overlap checks
│   ├── datasets.py         # torch Datasets
│   └── samplers.py         # PxK batch sampler
├── models/                 # SHARED: model definitions
│   ├── backbones.py        # resnet18, dinov2_small, LoRA wrapping
│   ├── heads.py            # projection head
│   ├── losses.py           # contrastive, triplet, multi-similarity, arcface, supcon
│   ├── miners.py           # random, batch-hard
│   └── embedder.py         # Embedder: image(s) -> L2-normalised vectors
├── train/                  # PIPELINE
│   ├── runner.py           # config-driven training loop
│   ├── search.py           # Optuna studies (validation only)
│   ├── augment.py          # standard + head-camera augmentation
│   └── run_metadata.py     # config, seeds, commit, versions, split ids
├── evaluate/               # PIPELINE
│   ├── retrieval.py        # Recall@K, MAP@R
│   ├── bootstrap.py        # confidence intervals
│   ├── calibrate.py        # threshold calibration
│   ├── system_trials.py    # reminder, memory, did-I, voice trial scoring
│   └── report_tables.py    # results/*.csv and figures
├── export/                 # PIPELINE -> BRAIN artefacts
│   └── artifacts.py
├── perception/             # BRAIN
│   ├── detector.py         # YOLO-World wrapper
│   ├── object_matcher.py   # Embedder + Gallery + threshold
│   ├── faces.py            # YuNet + SFace + face gallery
│   ├── gallery.py          # in-memory nearest-neighbour index
│   ├── tracker.py          # IoU tracker + label smoothing
│   └── pipeline.py         # per-frame orchestration
├── memory/                 # BRAIN
│   ├── db.py               # SQLite connection, migrations
│   ├── store.py            # repository: entities, examples, sightings, events, reminders, consent
│   ├── events.py           # sighting + up-close event rules
│   └── forget.py           # transactional deletion + file cleanup + retention
├── enrolment/
│   └── service.py          # enrolment sessions (items and people)
├── reminders/
│   └── engine.py           # trigger evaluation, delivery
├── assistant/
│   ├── speech.py           # faster-whisper wrapper
│   ├── commands.py         # fixed command set + argument validation
│   ├── llm.py              # LlmClient interface; CloudLlm and OllamaLlm implementations
│   ├── cloud.py            # the only module that talks to the cloud provider: allow-list, timeouts, rate limit, cloud_enabled
│   ├── ask.py              # ask about what I see: face blur, resize, strip metadata, one frame
│   ├── fallback.py         # rule-based parser
│   └── service.py          # chooses path, runs command, confirmation flow
├── video/
│   └── search.py           # offline video -> sightings
└── api/
    ├── app.py              # FastAPI factory, lifespan (model loading)
    ├── security.py         # pairing code, origin check
    ├── rest/               # routers: entities, enrolments, memory, reminders, assistant, settings, video
    ├── ws.py               # /ws/glasses, /ws/audience hub
    └── schemas.py          # Pydantic models
configs/                    # training/eval YAML per rung; app.yaml for the brain
web/                        # Next.js: app/headset, app/audience, app/memory, components/
app/app.py                  # Streamlit lab app (prototype, kept)
tests/                      # unit/, pipeline/, api/, test_repo_hygiene.py
```

### 3.2 Module dependency rules

```mermaid
flowchart TB
    api --> assistant & enrolment & reminders & memory & perception & video
    assistant --> memory & enrolment & perception
    enrolment --> perception & memory
    reminders --> memory
    video --> perception & memory
    perception --> models
    memory --> common
    train --> models & data
    evaluate --> models & data
    export --> models
    perception -.loads.-> artifacts[(artifacts/)]
    export -.writes.-> artifacts
```

Rules: `api` is the only module that knows HTTP; `perception` never touches the database; `memory` never imports models; pipeline modules (`data`, `train`, `evaluate`, `export`) are never imported by the brain.

## 4. Interface viewpoint

Small interfaces, deep modules (AGENTS.md). Signatures are design intent; exact types are settled in each spec.

```python
# models/embedder.py
class Embedder(Protocol):
    name: str  # "zen-ft-rung8", "dinov2-frozen"
    dim: int

    def embed(self, crops: list[np.ndarray]) -> np.ndarray: …  # (n, dim), L2-normalised


# perception/gallery.py
class Gallery:
    def add(self, entity_id: int, vectors: np.ndarray) -> None: …
    def remove(self, entity_id: int) -> None: …
    def search(self, queries: np.ndarray) -> list[Match]: …  # best entity + score per query


# perception/pipeline.py
class PerceptionPipeline:
    def process(self, frame: Frame) -> FrameResult: …  # detections, faces, tracks
    def set_object_model(self, name: Literal["trained", "untrained"]) -> None: …


# memory/events.py
class EventRecorder:
    def observe(self, result: FrameResult, session_id: int) -> list[MemoryEvent]: …  # sightings, up-close


# memory/store.py
class MemoryStore:
    def create_entity(self, e: NewEntity) -> Entity: …
    def add_examples(self, entity_id: int, ex: list[NewExample]) -> None: …
    def last_sighting(self, entity_id: int) -> Sighting | None: …
    def people_seen_since(self, t: datetime) -> list[PersonSeen]: …
    def upclose_since(self, entity_id: int, t: datetime) -> list[UpCloseEvent]: …
    def reminders(self, status: str | None = None) -> list[Reminder]: …


# memory/forget.py
def forget(store: MemoryStore, entity_id: int) -> DeletionReport: …
def apply_retention(store: MemoryStore, now: datetime, days: int) -> DeletionReport: …


# reminders/engine.py
class ReminderEngine:
    def on_events(self, events: list[MemoryEvent]) -> list[FiredReminder]: …


# enrolment/service.py
class EnrolmentService:
    def start(self, req: EnrolRequest) -> Enrolment: …  # consent required for people
    def feed(self, result: FrameResult) -> Enrolment | None: …  # returns when done/failed


# assistant/service.py
class Assistant:
    def handle_text(self, text: str, ctx: ConversationCtx) -> Reply: …
    def handle_audio(self, audio: bytes, ctx: ConversationCtx) -> Reply: …  # deletes audio


# assistant/ask.py
class AskService:
    def ask(self, question: str, frame: Frame) -> Reply: …  # blurs faces; no send if detection fails


# train/runner.py
def run(config_path: Path) -> RunResult: …
# evaluate/retrieval.py
def evaluate(embedder: Embedder, split: SplitRef) -> RetrievalMetrics: …
```

## 5. Structure viewpoint

### 5.1 Runtime domain classes

```mermaid
classDiagram
    class Frame {
        +int frame_id
        +datetime ts
        +ndarray image
        +int session_id
    }
    class Detection {
        +Box box
        +str kind
        +float det_score
        +ndarray crop
    }
    class Match {
        +int entity_id
        +float score
        +bool confident
    }
    class Track {
        +int track_id
        +Box box
        +Match match
        +int stable_frames
        +datetime first_confident_at
        +float area_share
    }
    class FrameResult {
        +Frame frame
        +list~Track~ object_tracks
        +list~Track~ face_tracks
        +int latency_ms
    }
    class MemoryEvent {
        <<abstract>>
        +int entity_id
        +datetime at
    }
    class SightingEvent
    class UpCloseEvent
    class SeenForOneSecond
    MemoryEvent <|-- SightingEvent
    MemoryEvent <|-- UpCloseEvent
    MemoryEvent <|-- SeenForOneSecond
    FrameResult "1" o-- "*" Track
    Track --> Match
    Detection --> Track : becomes
```

### 5.2 Perception and matching

```mermaid
classDiagram
    class Embedder {
        <<interface>>
        +str name
        +int dim
        +embed(crops) ndarray
    }
    class TorchEmbedder {
        -Module model
        -transforms
        +embed(crops) ndarray
    }
    class SFaceEmbedder {
        +embed(crops) ndarray
    }
    class Gallery {
        -dict~int, ndarray~ vectors
        +add(entity_id, vectors)
        +remove(entity_id)
        +search(queries) list~Match~
    }
    class ObjectMatcher {
        -Embedder embedder
        -Gallery gallery
        -float threshold
        -dict~int,str~ lookalike_group
        +match(detections) list~Match~
    }
    class FaceRecognizer {
        -YuNet detector
        -SFaceEmbedder embedder
        -Gallery gallery
        -float threshold
        +recognize(image) list~Track~
    }
    class Detector {
        -YOLOWorld model
        -list~str~ prompts
        +set_prompts(prompts)
        +detect(image) list~Detection~
    }
    class Tracker {
        +update(matches, detections) list~Track~
    }
    class PerceptionPipeline {
        -Detector detector
        -ObjectMatcher trained
        -ObjectMatcher untrained
        -FaceRecognizer faces
        -Tracker tracker
        +process(frame) FrameResult
        +set_object_model(name)
    }
    Embedder <|.. TorchEmbedder
    Embedder <|.. SFaceEmbedder
    ObjectMatcher --> Embedder
    ObjectMatcher --> Gallery
    FaceRecognizer --> SFaceEmbedder
    FaceRecognizer --> Gallery
    PerceptionPipeline --> Detector
    PerceptionPipeline --> ObjectMatcher
    PerceptionPipeline --> FaceRecognizer
    PerceptionPipeline --> Tracker
```

### 5.3 Memory, reminders, assistant

```mermaid
classDiagram
    class MemoryStore {
        +create_entity()
        +add_examples()
        +record_sighting()
        +record_upclose()
        +last_sighting()
        +people_seen_since()
        +upclose_since()
        +add_reminder()
        +mark_delivered()
    }
    class EventRecorder {
        -dict last_logged_at
        -dict upclose_started_at
        +observe(result, session_id) list~MemoryEvent~
    }
    class ReminderEngine {
        +on_events(events) list~FiredReminder~
    }
    class EnrolmentService {
        +start(req) Enrolment
        +confirm_consent(id, yes)
        +feed(result) Enrolment
    }
    class Assistant {
        -list~LlmClient~ llms
        -AskService ask
        -FallbackParser fallback
        -CommandSet commands
        +handle_text(text, ctx) Reply
        +handle_audio(audio, ctx) Reply
    }
    class CommandSet {
        +name_this(args)
        +add_reminder(args)
        +where_last_seen(args)
        +who_did_i_see(args)
        +did_i(args)
        +list_reminders(args)
        +forget(args, confirmed)
        +ask_about_view(args)
    }
    class LlmClient {
        <<interface>>
        +choose_tool(text, tools, timeout) ToolCall
    }
    class CloudLlm
    class OllamaLlm
    class AskService {
        +ask(question, frame) Reply
    }
    class CloudClient {
        +allowed() bool
        +describe(jpeg, question, timeout) str
        +choose_tool(text, tools, timeout) ToolCall
    }
    class FallbackParser {
        +parse(text) ToolCall
    }
    EventRecorder --> MemoryStore
    ReminderEngine --> MemoryStore
    EnrolmentService --> MemoryStore
    Assistant --> LlmClient
    CloudLlm ..|> LlmClient
    OllamaLlm ..|> LlmClient
    CloudLlm --> CloudClient
    Assistant --> AskService
    AskService --> CloudClient
    Assistant --> FallbackParser
    Assistant --> CommandSet
    CommandSet --> MemoryStore
    CommandSet --> EnrolmentService
```

### 5.4 Training pipeline classes

```mermaid
classDiagram
    class RunConfig {
        +str rung
        +str backbone
        +str trainable
        +str loss
        +str miner
        +dict augment
        +dict optim
        +list~int~ seeds
        +SplitRef splits
    }
    class Runner {
        +run(config) RunResult
    }
    class Searcher {
        +study(config, space, n_trials) BestParams
    }
    class RunResult {
        +Path run_dir
        +dict val_metrics
        +Path weights
        +RunMetadata meta
    }
    class Evaluator {
        +evaluate(embedder, split) RetrievalMetrics
    }
    class RetrievalMetrics {
        +float recall_at_1
        +float recall_at_5
        +float map_at_r
        +tuple ci95
    }
    Runner --> RunConfig
    Searcher --> Runner
    Runner --> RunResult
    Evaluator --> RetrievalMetrics
```

## 6. Interaction viewpoint

### 6.1 Teach a new item / enrol a person (use case "Teach a new item", use case "Enrol a person")

```mermaid
sequenceDiagram
    autonumber
    actor W as Wearer
    participant H as Headset view
    participant A as Assistant
    participant E as EnrolmentService
    participant P as PerceptionPipeline
    participant S as MemoryStore
    W->>H: "this is Omar"
    H->>A: text / audio
    A->>E: start(name=Omar, type=person)
    E-->>H: ask "Does Omar agree to be recognised?"
    W->>H: "yes"
    H->>E: confirm_consent(yes)
    E->>S: store consent record
    loop up to 10 s, until ~10 good crops
        P-->>E: feed(FrameResult)
        E->>E: pick largest face, reject small/blurred
    end
    E->>S: create entity + examples
    E->>P: gallery.add(entity, vectors)
    E-->>H: "Learned Omar"
```

### 6.2 Voice command with fallback (use case "Voice command")

```mermaid
sequenceDiagram
    autonumber
    participant H as Headset view
    participant API as api.rest
    participant SP as assistant.speech
    participant A as Assistant
    participant CL as CloudLlm
    participant L as OllamaLlm
    participant F as FallbackParser
    participant C as CommandSet
    H->>API: POST /api/assistant/voice (audio)
    API->>SP: transcribe(audio)
    SP-->>API: transcript (audio file deleted)
    API->>A: handle_text(transcript)
    A->>CL: choose_tool(text only, tools, timeout=5s)
    alt valid tool call
        CL-->>A: ToolCall
    else cloud off / timeout / invalid
        A->>L: choose_tool(text, tools, timeout=5s)
        L-->>A: ToolCall or failure
    end
    opt still no valid call
        A->>F: parse(text)
        F-->>A: ToolCall or none
    end
    A->>C: run(tool, validated args)
    C-->>A: result
    A-->>API: Reply(text, evidence, handled_by)
    API-->>H: reply → card + speech
```

### 6.3 Where did I leave it (use case "Where did I leave it")

```mermaid
sequenceDiagram
    participant A as Assistant
    participant C as CommandSet
    participant S as MemoryStore
    A->>C: where_last_seen(name="keys")
    C->>S: resolve_name("keys")
    S-->>C: entity 12
    C->>S: last_sighting(12)
    S-->>C: Sighting(08:12, nearby=[laptop], snapshot)
    C-->>A: "Last seen at 08:12 near the laptop" + snapshot URL
```

### 6.4 Forget (use case "Forget")

```mermaid
sequenceDiagram
    autonumber
    participant A as Assistant
    participant C as CommandSet
    participant FG as memory.forget
    participant DB as SQLite
    participant FS as Files
    participant P as PerceptionPipeline
    A->>C: forget(name=Omar, confirmed=false)
    C-->>A: needs confirmation
    A->>C: forget(name=Omar, confirmed=true)
    C->>FG: forget(entity_id)
    FG->>DB: BEGIN, collect file paths, DELETE entity (cascade), COMMIT
    FG->>FS: delete snapshot and example files
    FG->>P: gallery.remove(entity_id)
    FG-->>C: DeletionReport(counts)
    C-->>A: "Deleted Omar: 12 examples, 30 sightings, 1 reminder"
```

### 6.5 Video search (use case "Video search")

```mermaid
sequenceDiagram
    participant M as Memory view
    participant API as api.rest
    participant V as video.search
    participant P as PerceptionPipeline
    participant S as MemoryStore
    M->>API: POST /api/videos (file)
    API->>V: process(file, fps=4) in worker
    loop sampled frames
        V->>P: process(frame)
        P-->>V: FrameResult
        V->>S: record sightings (session=video)
    end
    M->>API: GET /api/videos/{id}/last-seen?entity=keys
    API-->>M: timestamp + frame
```

### 6.6 Train and evaluate a rung (use case "Train and evaluate a rung")

```mermaid
sequenceDiagram
    actor ML as ML engineer
    participant R as train.runner
    participant SR as train.search
    participant EV as evaluate
    participant X as export
    ML->>R: run configs/rung4.yaml
    R->>R: write run metadata (config, seed, commit, split ids)
    opt search enabled
        R->>SR: study on validation folds (never test)
        SR-->>R: best params
    end
    R->>R: train final config, early stop on validation
    R->>EV: calibrate threshold on validation
    ML->>EV: evaluate run on 3 test sets
    EV-->>ML: results/rung4_*.csv with 95% CIs
    ML->>X: export best rung → artifacts/zen-ft/
```

### 6.7 Ask about what I see (use case "Ask about what I see")

```mermaid
sequenceDiagram
    autonumber
    participant H as Headset view
    participant A as Assistant
    participant K as assistant.ask
    participant P as perception.faces
    participant CL as assistant.cloud
    participant V as Cloud vision model
    H->>A: "what is this?" (voice or typed)
    A->>A: tool = ask_about_view(question)
    A->>K: ask(question, latest frame)
    K->>CL: allowed? (cloud_enabled, key, rate limit)
    alt not allowed
        CL-->>K: refused (reason)
        K-->>A: "Cloud answers are off" or "One moment"
    else allowed
        K->>P: detect faces(frame)
        alt face detection failed
            P-->>K: error
            K-->>A: "I can't send this view right now" (nothing sent)
        else faces found or none
            P-->>K: boxes
            K->>K: blur faces + margin, resize to 1024 px, strip metadata
            K->>H: cloud indicator on (via WebSocket)
            K->>CL: describe(jpeg, question, timeout=8s)
            CL->>V: HTTPS request (no tools)
            alt answer within 8 s
                V-->>CL: text
                CL-->>K: answer
            else timeout / no internet
                CL-->>K: unavailable
            end
            K->>H: cloud indicator off
            K-->>A: Reply(answer, source=cloud_vision)
        end
    end
    A-->>H: card labelled "cloud model (pretrained)" + speech
```

The answer is never parsed for commands and nothing is written to the memory database (`ask-no-tools`).

## 7. State dynamics viewpoint

### 7.1 Reminder

```mermaid
stateDiagram-v2
    [*] --> pending: created
    pending --> delivered: trigger seen ≥ 1 s
    delivered --> pending: repeat = true
    pending --> cancelled: wearer cancels
    delivered --> dismissed: wearer dismisses card
    pending --> [*]: trigger entity forgotten (cascade)
    delivered --> [*]
    dismissed --> [*]
    cancelled --> [*]
```

### 7.2 Enrolment

```mermaid
stateDiagram-v2
    [*] --> awaiting_consent: person
    [*] --> collecting: item
    awaiting_consent --> collecting: "yes"
    awaiting_consent --> cancelled: "no" / 10 s timeout
    collecting --> done: ≥ 10 good crops (or ≥ 5 at 10 s)
    collecting --> failed: < 5 good crops at 10 s
    done --> [*]
    failed --> [*]
    cancelled --> [*]
```

### 7.3 Track label

```mermaid
stateDiagram-v2
    [*] --> tentative: new detection
    tentative --> confirmed: same confident match 3 frames
    tentative --> lost: not seen 5 frames
    confirmed --> confirmed: match holds
    confirmed --> uncertain: score below threshold
    uncertain --> confirmed: match back within 3 frames
    uncertain --> lost: not seen 5 frames
    lost --> [*]
```

### 7.4 Up-close event

```mermaid
stateDiagram-v2
    [*] --> idle
    idle --> timing: confirmed item, area share ≥ 15%
    timing --> idle: area drops or label lost before 2 s
    timing --> logged: 2 s reached → UpCloseEvent
    logged --> cooldown
    cooldown --> idle: 60 s passed
```

## 8. Algorithm viewpoint

### 8.1 Matching with lookalike exclusivity (`mine-name-only-if-sure`)

```text
for each frame:
    E = embed(crops)                          # (n, d), L2-normalised
    S = E @ G.T                               # cosine similarity to all gallery vectors
    s[i, e] = max over e's examples           # best example per entity
    candidates = {(i, e, s[i,e]) : s[i,e] >= threshold_model}
    sort candidates by score, descending
    assigned_det, assigned_entity = {}, {}
    for (i, e, score) in candidates:          # greedy one-to-one assignment
        if i not in assigned_det and e not in assigned_entity:
            assign(i, e, score)
    unassigned detections -> no name ("not sure" if best score within margin of threshold)
```

### 8.2 Threshold calibration (`train-threshold`)

On the validation split, compute positive (same entity) and negative (different entity, including lookalikes) similarity scores. Choose the threshold that maximises F1 of "correctly named vs not named" subject to precision ≥ 0.95 (a wrong name is worse than no name). Store it with the model artefact.

### 8.3 Sighting logging (`where-log-sightings`)

A confirmed track logs a sighting if `now - last_logged_at[entity] >= 10 s`; the snapshot is the full frame downscaled to ≤ 640 px; `nearby` = names of other confirmed tracks in the frame.

### 8.4 Reminder firing (`remind-fire`)

`SeenForOneSecond` is emitted when a track has been confirmed for ≥ 1 s continuously. The engine fires every pending reminder whose trigger is that entity, marks it delivered (unless repeating) and links the sighting.

### 8.5 Fallback parser (`voice-fallback-parser`)

Ordered patterns over the normalised transcript (lower-case, punctuation removed): `^(this is|meet) (my )?(?P<name>.+)$` → name_this; `^remind me to (?P<text>.+) when i see (my )?(?P<name>.+)$` → add_reminder; `^where (is|are) (my )?(?P<name>.+)$` → where_last_seen; `^who did i see( today)?$` → who_did_i_see; `^did i (?P<verb>\w+) (my )?(?P<name>.+?)( today)?$` → did_i; `^(list|show) (my )?reminders$` → list_reminders; `^forget (?P<name>.+)$` → forget. Names are resolved against known entities with fuzzy matching (ratio ≥ 0.8).

### 8.6 Retrieval metrics (`train-evaluate`)

Recall@K: for each query, does any of its K nearest gallery items (excluding itself) share its label? MAP@R per Musgrave et al. (2020): with R = number of other items of the query's class, average precision over the top-R neighbours. 95% CI: 1,000 bootstrap resamples of queries.

### 8.7 Blur and duplicate filters (`data-drop-blurry`, `data-drop-duplicates`)

Blur: variance of the Laplacian of the grey crop; drop below a threshold set from the 10th percentile of a hand-checked sample. Duplicates: 64-bit perceptual hash; within a clip, drop a crop whose Hamming distance to a kept crop is ≤ 4.

## 9. Resource viewpoint

| Resource | Design |
|---|---|
| Threads | One asyncio loop; a thread pool of 2 workers for inference; video jobs in a separate worker with a timeout |
| GPU/accelerator | MPS on Mac, CUDA if present, CPU fallback; models loaded once at start-up |
| Memory | All models ≤ 6 GB (`speed-ram`); galleries in RAM (float32) |
| Disk | Snapshots ≤ 640 px JPEG (~60 KB); 7-day retention; datasets and runs outside git |
| Time limits | Each LLM tool call 5 s; cloud vision answer 8 s; at most one ask every 3 s; enrolment 10 s; consent answer 10 s; audio ≤ 15 s; video ≤ 2 min |
| Network | Local Wi-Fi for the live loop (frames ~30–60 KB at 640 px); outbound HTTPS to the cloud provider only from `assistant.cloud`, only for command text and face-blurred frames ≤ 1024 px |

## 10. Design patterns used

| Pattern | Where | Why |
|---|---|---|
| Strategy | `Embedder` implementations; loss functions | Swap trained/untrained models and losses by config |
| Repository | `MemoryStore` | Keep SQL in one place; testable with a temp database |
| Observer / pipeline | Frame → events → reminders | Each stage independent and testable |
| State machine | Reminders, enrolment, tracks, up-close | Explicit, testable transitions |
| Command | `CommandSet` | Fixed allowed actions; validation in one place |
| Fallback (circuit breaker light) | Cloud LLM → Ollama → fallback parser; cloud vision → "can't reach the cloud" | Robust demo, works offline |
| Gateway | `assistant.cloud` is the single exit to the cloud | One place to enforce what may be sent |
| Factory | `api.app.create_app(settings)` | Test app with fakes |
