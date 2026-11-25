# 13 — API: how the pages talk to the laptop app

> **In short.** The **API** is the set of web addresses and messages the phone, audience and memory pages use to talk to the laptop app: normal requests (REST) and a live two-way connection (WebSocket), plus the fixed list of commands the language model may choose from. The same thing in machine-readable form is in [`api/openapi.yaml`](api/openapi.yaml) (OpenAPI is a standard format for describing APIs).
>
> **Who reads it:** Members 2 and 3 (the laptop app and the pages must agree on this).

| Field | Value |
|---|---|
| Machine-readable spec | [`api/openapi.yaml`](api/openapi.yaml) (OpenAPI 3.1) |
| Decisions | [Decision 5 (one server, one frame at a time)](adr/0005-fastapi-websocket-backpressure.md), [Decision 8 (local language model with fallback, replaced)](adr/0008-llm-with-fallback.md) |
| Requirements | "Where did I leave it" requirements, "Teach a new item" requirements, "Reminders" requirements, "Faces and people" requirements, "Voice and commands" requirements, "Did I do it today" requirements, "Forget" requirements, "Video search" requirements, "Screens" requirements, "Security" requirements |

## 1. Conventions

- Base URL: `https://<laptop-ip>:8000`. Local network only (`security-https-local`).
- JSON, UTF-8. Times ISO-8601 UTC. Boxes `[x1, y1, x2, y2]` normalised to 0–1.
- **Pairing:** the laptop shows a 6-digit code at start-up; a client calls `POST /api/pair` with it and receives a session token, sent afterwards as `Authorization: Bearer <token>` (REST) or `?token=` on the WebSocket URL (`security-pairing-code`).
- **Origin check:** only the brain's own web origin is accepted for browser requests.
- FastAPI serves interactive docs at `/docs` in development only.
- Versioning: the API is unversioned during the course; breaking changes update this document and the OpenAPI file in the same pull request.

## 2. Error format

```json
{ "error": { "code": "ENTITY_NOT_FOUND", "message": "No person or item called 'Omer'.", "details": { "suggestion": "Omar" } } }
```

| HTTP | Codes |
|---|---|
| 400 | `VALIDATION_ERROR`, `AMBIGUOUS_NAME`, `CONSENT_REQUIRED` |
| 401 | `NOT_PAIRED` |
| 404 | `ENTITY_NOT_FOUND`, `REMINDER_NOT_FOUND`, `ENROLMENT_NOT_FOUND`, `VIDEO_NOT_FOUND` |
| 409 | `NAME_TAKEN`, `ENROLMENT_IN_PROGRESS`, `CONFIRMATION_REQUIRED` |
| 413 | `FILE_TOO_LARGE` |
| 415 | `UNSUPPORTED_MEDIA` |
| 503 | `MODEL_NOT_READY` |

## 3. REST endpoints

| Method | Path | Request | Response | Requirement |
|---|---|---|---|---|
| POST | `/api/pair` | `{code}` | `{token, expires_at}` | `security-pairing-code` |
| GET | `/api/health` | — | `{status, models:{object_trained, object_frozen, detector, faces, speech, llm}, db}` | `reliable-start-60s` |
| GET | `/api/entities` | `?type=person\|item` | `Entity[]` | `screen-memory-page` |
| GET | `/api/entities/{id}` | — | `EntityDetail` | `screen-memory-page` |
| PATCH | `/api/entities/{id}` | `{name?, kind?, lookalike_group?}` | `Entity` | `screen-memory-page` |
| DELETE | `/api/entities/{id}` | `?confirm=true` | `DeletionReport` | `forget-by-name`, `forget-delete-all`, `forget-gone-from-view`, `forget-report` |
| POST | `/api/enrolments` | `EnrolRequest` | `Enrolment` 202 | `teach-start`, `teach-pick-target`, `teach-collect-pictures`, `teach-no-retraining`, `teach-new-kind` |
| POST | `/api/enrolments/{id}/consent` | `{agreed: bool, method}` | `Enrolment` | `faces-consent-first` |
| GET | `/api/enrolments/{id}` | — | `Enrolment` | `teach-collect-pictures` |
| GET | `/api/entities/{id}/last-seen` | — | `LastSeen` | `where-last-seen`, `where-honest-wording` |
| GET | `/api/sightings` | `?entity_id&type&since&until&limit=50` | `Sighting[]` | `where-sightings-list` |
| GET | `/api/people/seen` | `?since` (default local midnight) | `PersonSeen[]` | `faces-who-today` |
| GET | `/api/did-i` | `?entity_id&since` | `DidI` | `did-i-answer`, `did-i-honest-wording` |
| GET | `/api/reminders` | `?status` | `Reminder[]` | `remind-manage` |
| POST | `/api/reminders` | `ReminderCreate` | `Reminder` 201 | `remind-on-item`, `remind-on-person` |
| PATCH | `/api/reminders/{id}` | `{text?, status?, repeat?}` | `Reminder` | `remind-manage` |
| DELETE | `/api/reminders/{id}` | — | 204 | `remind-manage` |
| POST | `/api/assistant/chat` | `ChatRequest` | `ChatResponse` | `voice-understand-command`, `voice-fallback-parser`, `voice-typing-works`, `voice-confirm-deletes` |
| POST | `/api/assistant/voice` | multipart `audio` (webm/ogg/wav/m4a, ≤ 15 s, ≤ 2 MB) | `VoiceResponse` | `voice-push-to-talk`, `voice-speech-to-text-local`, `voice-delete-audio` |
| POST | `/api/videos` | multipart `file` (mp4/mov, ≤ 200 MB, ≤ 2 min) | `VideoJob` 202 | `video-upload`, `security-upload-checks` |
| GET | `/api/videos/{id}` | — | `VideoJob` | `video-process` |
| GET | `/api/videos/{id}/last-seen` | `?entity_id` | `VideoLastSeen` | `video-last-seen` |
| GET | `/api/snapshots/{date}/{file}` | — | `image/jpeg` | `where-honest-wording` |
| GET | `/api/settings` | — | `Settings` | `mine-model-switch` |
| PUT | `/api/settings/object-model` | `{mode: "trained" \| "untrained"}` | `Settings` | `mine-model-switch`, `screen-model-switch-button` |
| PUT | `/api/settings/cloud` | `{enabled: boolean}` | `Settings` | `ask-cloud-switch` |
| GET | `/api/models` | — | `ModelInfo[]` (name, kind, trained_by, runs_on, threshold) | `easy-trained-vs-pretrained` |
| GET | `/api/training/summary` | — | `{rungs: [{rung, test_set, recall_at_1, ci}]}` | `screen-audience-mirror` |
| POST | `/api/admin/forget-everything` | `{confirm_1: true, confirm_2: "FORGET EVERYTHING"}` | `DeletionReport` | `forget-everything` |

## 4. Main schemas

```python
class Entity(BaseModel):
    id: int
    name: str  # 1–60 chars
    type: Literal["person", "item"]
    kind: str | None
    lookalike_group: str | None
    is_trained_item: bool
    example_count: int
    has_consent: bool  # people only
    created_at: datetime


class EnrolRequest(BaseModel):
    name: str
    type: Literal["person", "item"]
    kind: str | None = None  # items: detector prompt
    track_id: int | None = None  # tapped box; None = automatic target


class Enrolment(BaseModel):
    id: str
    status: Literal["awaiting_consent", "collecting", "done", "failed", "cancelled"]
    good_crops: int
    entity: Entity | None
    message: str


class LastSeen(BaseModel):
    entity: Entity
    seen_at: datetime | None
    nearby: list[str]
    snapshot_url: str | None
    confidence: float | None
    answer: str  # "Last seen at 08:12 near the laptop." / "I haven't seen … yet."


class PersonSeen(BaseModel):
    entity: Entity
    first_seen: datetime
    last_seen: datetime
    sightings: int


class DidI(BaseModel):
    entity: Entity
    seen_up_close: bool
    at: datetime | None
    snapshot_url: str | None
    answer: str  # "I saw your medicine held up close at 08:14."


class ReminderCreate(BaseModel):
    trigger_entity_id: int
    text: str  # 1–280 chars
    repeat: bool = False
    source: Literal["typed", "voice", "assistant"] = "typed"


class Reminder(BaseModel):
    id: int
    trigger: Entity
    text: str
    status: Literal["pending", "delivered", "dismissed", "cancelled"]
    repeat: bool
    created_at: datetime
    delivered_at: datetime | None


class ChatRequest(BaseModel):
    message: str  # ≤ 500 chars
    conversation_id: str | None = None
    confirm: bool | None = None  # answer to a pending confirmation


class ChatResponse(BaseModel):
    reply: str
    handled_by: Literal["cloud_llm", "local_llm", "fallback", "cloud_vision", "none"]
    tool: str | None
    needs_confirmation: bool = False
    evidence: list[Evidence] = []  # snapshot URLs, times
    conversation_id: str


class VoiceResponse(ChatResponse):
    transcript: str  # returned to the client, not stored


class DeletionReport(BaseModel):
    entity_name: str | None
    examples: int
    sightings: int
    upclose_events: int
    reminders: int
    consent: int
    files: int
    pending_file_cleanup: int
```

## 5. WebSocket protocol

### 5.1 `/ws/glasses?token=…` (headset)

One frame in flight: the client sends the next `frame` only after the `detections` for the previous one arrive (Decision 5 (one server, one frame at a time)).

Client → server:

```json
{ "type": "hello", "device": "phone-headset", "mode": "headset" }
{ "type": "frame", "frame_id": 1042, "ts": 1794048000123, "jpeg_b64": "/9j/4AAQ…" }
{ "type": "tap", "track_id": 7 }
```

Server → client:

```json
{ "type": "detections", "frame_id": 1042, "latency_ms": 212, "items": [
  { "track_id": 7, "entity_id": 3, "label": "Omar", "type": "person", "confidence": 0.71, "state": "confirmed", "box": [0.41, 0.18, 0.58, 0.47] },
  { "track_id": 9, "entity_id": 12, "label": "Sara's bottle", "type": "item", "confidence": 0.93, "state": "confirmed", "box": [0.62, 0.55, 0.71, 0.88] },
  { "track_id": 10, "entity_id": null, "label": null, "type": "item", "confidence": 0.41, "state": "unsure", "box": [0.20, 0.55, 0.29, 0.88] }
] }
{ "type": "reminder", "reminder_id": 21, "text": "Ask about the deadline", "trigger": { "id": 3, "name": "Omar" }, "speak": true }
{ "type": "enrolment", "id": "en_8f2", "status": "awaiting_consent", "message": "Does Omar agree to be recognised?" }
{ "type": "assistant", "reply": "Last seen at 08:12 near the laptop.", "speak": true, "evidence": [{ "snapshot_url": "/api/snapshots/2026-11-23/8c1e.jpg" }] }
{ "type": "cloud", "state": "sending" }
{ "type": "assistant", "reply": "It looks like a digital multimeter.", "speak": true, "source": "cloud_vision", "trained_by": "pretrained" }
{ "type": "cloud", "state": "idle" }
{ "type": "error", "code": "MODEL_NOT_READY", "message": "Models are still loading" }
```

`cloud` messages drive the "sending to cloud" indicator (`ask-sending-sign`); `state` is `sending`, `idle` or `unavailable`.

Unknown faces are never sent with a name; at most `{"type": "person", "label": null, "state": "unknown"}` (`faces-strangers-unknown`).

### 5.2 `/ws/audience?token=…`

Receives the same `detections`, `reminder`, `enrolment`, `assistant` and `cloud` messages, plus:

```json
{ "type": "frame_preview", "frame_id": 1042, "jpeg_b64": "…" }
{ "type": "log", "ts": "2026-11-23T10:05:10Z", "line": "Sighting: Sara's bottle (0.93) near laptop" }
{ "type": "metrics", "fps": 4.2, "latency_ms_p50": 230, "object_model": { "name": "zen-ft", "trained_by": "us" } }
```

## 6. Assistant tool schemas (fixed command set)

The language models (cloud first, then Ollama) may only call these tools; arguments are validated locally against the schema before running (`voice-fixed-commands`, `voice-cloud-text-only`, `security-text-is-data`). The fallback parser produces the same calls. The cloud language model receives only the command text and these schemas, never audio, images or memory data.

| Tool | Parameters | Returns | Confirmation |
|---|---|---|---|
| `name_this` | `name: string`, `type: "person"\|"item"`, `kind?: string` | Enrolment (people → consent question) | Consent for people |
| `add_reminder` | `name: string` (trigger), `text: string`, `repeat?: boolean` | Reminder | No |
| `where_last_seen` | `name: string` | LastSeen | No |
| `who_did_i_see` | `since_minutes?: integer` (default since midnight) | PersonSeen[] | No |
| `did_i` | `name: string`, `since_minutes?: integer` | DidI | No |
| `list_reminders` | `status?: "pending"\|"delivered"` | Reminder[] | No |
| `forget` | `name: string`, `confirmed: boolean` | DeletionReport or confirmation request | **Yes** |
| `ask_about_view` | `question: string` (≤ 300 chars) | Answer text from the cloud vision model (read-only; all "Ask about what I see" requirements) | No |

`ask_about_view` is handled by `assistant.ask`: it takes the latest frame of the headset stream, blurs faces, and sends one frame plus the question to the cloud vision model, which is given **no tools**. Its answer is returned as `ChatResponse.reply` with `handled_by = "cloud_vision"`.

Example tool definition sent to the language model (the same schema for the cloud model and Ollama):

```json
{ "type": "function", "function": {
  "name": "add_reminder",
  "description": "Create a reminder that fires when the named person or item is seen.",
  "parameters": { "type": "object", "required": ["name", "text"], "properties": {
    "name": { "type": "string", "description": "Who or what triggers it, e.g. 'Omar' or 'bag'" },
    "text": { "type": "string", "maxLength": 280, "description": "What to remind, e.g. 'pack the charger'" },
    "repeat": { "type": "boolean", "default": false } } } } }
```

## 7. Internal interfaces

| Interface | Producer → consumer | Format |
|---|---|---|
| Model artefact | `export` → brain | `artifacts/<name>/manifest.json`: `{name, kind, trained_by, dim, threshold, weights, weights_sha256, source_run, created_at}` |
| Results summary | `evaluate` → brain, report | `results/ladder_summary.csv`: `rung, test_set, metric, value, ci_low, ci_high, run` |
| Split files | `data.splits` → `train`, `evaluate` | `splits/<dataset>_v<k>/<split>.txt`, one sample path per line |
| Cloud request | `assistant.cloud` → cloud provider (HTTPS) | Command text + tool schemas; or one JPEG ≤ 1024 px, faces blurred, no metadata, + question. Nothing else (Decision 13 (cloud only on request)) |
| Run metadata | `train.runner` → everyone | `runs/<run>/metadata.json` (config, seeds, commit, versions, device, split hashes) |

## 8. Rate and size limits

| Limit | Value |
|---|---|
| Frames per client | ≤ 4 per second, one in flight, ≤ 2 MB each |
| Audio upload | ≤ 15 s, ≤ 2 MB |
| Chat message | ≤ 500 characters |
| Video upload | ≤ 200 MB, ≤ 2 minutes |
| Ask about what I see | ≤ 1 request every 3 s; question ≤ 300 characters; frame ≤ 1024 px; cloud answer timeout 8 s |
| Cloud language model | Timeout 5 s, then Ollama, then the fallback parser |
| Concurrent headset clients | 1 (a second one is refused) |
| Audience clients | ≤ 3 |
