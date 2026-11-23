# 13 — API Specification (REST, WebSocket, Assistant Tools)

| Field | Value |
|---|---|
| Machine-readable spec | [`api/openapi.yaml`](api/openapi.yaml) (OpenAPI 3.1) |
| Decisions | [ADR-0005](adr/0005-fastapi-websocket-backpressure.md), [ADR-0008](adr/0008-llm-with-fallback.md) |
| Requirements | FR-MEM, FR-ENR, FR-REM, FR-FAC, FR-VOI, FR-DID, FR-FGT, FR-VID, FR-UI, NFR-SEC |

## 1. Conventions

- Base URL: `https://<laptop-ip>:8000`. Local network only (NFR-SEC-001).
- JSON, UTF-8. Times ISO-8601 UTC. Boxes `[x1, y1, x2, y2]` normalised to 0–1.
- **Pairing:** the laptop shows a 6-digit code at start-up; a client calls `POST /api/pair` with it and receives a session token, sent afterwards as `Authorization: Bearer <token>` (REST) or `?token=` on the WebSocket URL (NFR-SEC-002).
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
| POST | `/api/pair` | `{code}` | `{token, expires_at}` | NFR-SEC-002 |
| GET | `/api/health` | — | `{status, models:{object_trained, object_frozen, detector, faces, speech, llm}, db}` | NFR-REL-005 |
| GET | `/api/entities` | `?type=person\|item` | `Entity[]` | FR-UI-008 |
| GET | `/api/entities/{id}` | — | `EntityDetail` | FR-UI-008 |
| PATCH | `/api/entities/{id}` | `{name?, kind?, lookalike_group?}` | `Entity` | FR-UI-008 |
| DELETE | `/api/entities/{id}` | `?confirm=true` | `DeletionReport` | FR-FGT-001…004 |
| POST | `/api/enrolments` | `EnrolRequest` | `Enrolment` 202 | FR-ENR-001…005 |
| POST | `/api/enrolments/{id}/consent` | `{agreed: bool, method}` | `Enrolment` | FR-FAC-003 |
| GET | `/api/enrolments/{id}` | — | `Enrolment` | FR-ENR-003 |
| GET | `/api/entities/{id}/last-seen` | — | `LastSeen` | FR-MEM-004, -005 |
| GET | `/api/sightings` | `?entity_id&type&since&until&limit=50` | `Sighting[]` | FR-MEM-006 |
| GET | `/api/people/seen` | `?since` (default local midnight) | `PersonSeen[]` | FR-FAC-005 |
| GET | `/api/did-i` | `?entity_id&since` | `DidI` | FR-DID-002, -003 |
| GET | `/api/reminders` | `?status` | `Reminder[]` | FR-REM-006 |
| POST | `/api/reminders` | `ReminderCreate` | `Reminder` 201 | FR-REM-001, -002 |
| PATCH | `/api/reminders/{id}` | `{text?, status?, repeat?}` | `Reminder` | FR-REM-006 |
| DELETE | `/api/reminders/{id}` | — | 204 | FR-REM-006 |
| POST | `/api/assistant/chat` | `ChatRequest` | `ChatResponse` | FR-VOI-003…005, -007 |
| POST | `/api/assistant/voice` | multipart `audio` (webm/ogg/wav/m4a, ≤ 15 s, ≤ 2 MB) | `VoiceResponse` | FR-VOI-001, -002, -008 |
| POST | `/api/videos` | multipart `file` (mp4/mov, ≤ 200 MB, ≤ 2 min) | `VideoJob` 202 | FR-VID-001, NFR-SEC-004 |
| GET | `/api/videos/{id}` | — | `VideoJob` | FR-VID-002 |
| GET | `/api/videos/{id}/last-seen` | `?entity_id` | `VideoLastSeen` | FR-VID-003 |
| GET | `/api/snapshots/{date}/{file}` | — | `image/jpeg` | FR-MEM-005 |
| GET | `/api/settings` | — | `Settings` | FR-REC-006 |
| PUT | `/api/settings/object-model` | `{mode: "trained" \| "untrained"}` | `Settings` | FR-REC-006, FR-UI-007 |
| GET | `/api/models` | — | `ModelInfo[]` (name, trained_by, threshold) | NFR-USE-005 |
| GET | `/api/training/summary` | — | `{rungs: [{rung, test_set, recall_at_1, ci}]}` | FR-UI-006 |
| POST | `/api/admin/forget-everything` | `{confirm_1: true, confirm_2: "FORGET EVERYTHING"}` | `DeletionReport` | FR-FGT-006 |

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
    answer: str  # "Last seen at 08:12 near the laptop." / "I haven't seen ... yet."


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
    handled_by: Literal["llm", "fallback", "none"]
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

One frame in flight: the client sends the next `frame` only after the `detections` for the previous one arrive (ADR-0005).

Client → server:

```json
{ "type": "hello", "device": "phone-headset", "mode": "headset" }
{ "type": "frame", "frame_id": 1042, "ts": 1794048000123, "jpeg_b64": "/9j/4AAQ..." }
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
{ "type": "error", "code": "MODEL_NOT_READY", "message": "Models are still loading" }
```

Unknown faces are never sent with a name; at most `{"type": "person", "label": null, "state": "unknown"}` (FR-FAC-004).

### 5.2 `/ws/audience?token=…`

Receives the same `detections`, `reminder`, `enrolment` and `assistant` messages, plus:

```json
{ "type": "frame_preview", "frame_id": 1042, "jpeg_b64": "..." }
{ "type": "log", "ts": "2026-11-23T10:05:10Z", "line": "Sighting: Sara's bottle (0.93) near laptop" }
{ "type": "metrics", "fps": 4.2, "latency_ms_p50": 230, "object_model": { "name": "zen-ft", "trained_by": "us" } }
```

## 6. Assistant tool schemas (fixed command set)

The language model may only call these tools; arguments are validated against the schema before running (FR-VOI-009, NFR-SEC-003). The fallback parser produces the same calls.

| Tool | Parameters | Returns | Confirmation |
|---|---|---|---|
| `name_this` | `name: string`, `type: "person"\|"item"`, `kind?: string` | Enrolment (people → consent question) | Consent for people |
| `add_reminder` | `name: string` (trigger), `text: string`, `repeat?: boolean` | Reminder | No |
| `where_last_seen` | `name: string` | LastSeen | No |
| `who_did_i_see` | `since_minutes?: integer` (default since midnight) | PersonSeen[] | No |
| `did_i` | `name: string`, `since_minutes?: integer` | DidI | No |
| `list_reminders` | `status?: "pending"\|"delivered"` | Reminder[] | No |
| `forget` | `name: string`, `confirmed: boolean` | DeletionReport or confirmation request | **Yes** |

Example tool definition sent to Ollama:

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
| Run metadata | `train.runner` → everyone | `runs/<run>/metadata.json` (config, seeds, commit, versions, device, split hashes) |

## 8. Rate and size limits

| Limit | Value |
|---|---|
| Frames per client | ≤ 4 per second, one in flight, ≤ 2 MB each |
| Audio upload | ≤ 15 s, ≤ 2 MB |
| Chat message | ≤ 500 characters |
| Video upload | ≤ 200 MB, ≤ 2 minutes |
| Concurrent headset clients | 1 (a second one is refused) |
| Audience clients | ≤ 3 |
