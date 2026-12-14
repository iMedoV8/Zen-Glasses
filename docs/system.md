# System: how Zen Glasses is built

> **In short.** How the parts fit together: the phone, the laptop app ("the brain"), the web pages and the cloud. It lists the code folders, the requests and live messages between the brain and the pages, the database tables, the screens, and the privacy measures. The team lead (the brain) and the screens worker (the pages) build to it; the endpoint table and message examples here are the contract between them.
>
> **Who reads it:** the team lead and the screens worker while they build; everyone before touching the brain or the pages.

## 1. The big picture

```mermaid
flowchart LR
    subgraph Phone[iPhone in the VR box]
        hv[Headset page<br/>camera + helmet view]
    end
    subgraph Laptop[Laptop: the brain]
        api[FastAPI server<br/>HTTPS + WebSocket]
        perc[Recognition<br/>YOLO-World + our model + faces]
        mem[(SQLite memory<br/>+ snapshots)]
        asst[Assistant<br/>speech to text, commands]
        gate[Cloud gate<br/>shrink, switch, limits]
    end
    subgraph Screens[Laptop / projector browser]
        aud[Audience page]
        memp[Memory page]
    end
    subgraph Cloud[Cloud providers, only on request]
        cstt[Speech to text]
        cllm[Language model]
        cvlm[Vision model]
    end
    hv -- "pictures, up to 8 a second" --> api
    api -- "labels, reminders, replies" --> hv
    api --> perc --> mem
    api --> asst
    api -- "mirror, scores, log" --> aud
    memp <--> api
    asst -- "command audio and text" --> gate
    mem -- "matching records, on a memory question" --> gate
    perc -- "one picture, on ask" --> gate
    gate --> cstt
    gate --> cllm
    gate --> cvlm
```

- The **iPhone** runs the `/headset` page as a Home Screen web app (so no browser bars cover the view; [Decision 17](design.md#decisions)). It sends camera pictures to the laptop and draws the labels it gets back, in two eye views.
- The **brain** runs on the laptop. For each picture: YOLO-World finds objects → our model makes fingerprints and names them (or says "not sure") → YuNet and SFace handle faces → sightings, reminders and up-close events are saved in SQLite.
- The **pages** are plain HTML, CSS and JavaScript files that the brain serves itself ([Decision 16](design.md#decisions)): `/headset` (phone), `/audience` (projector), `/memory` and `/pair` (laptop). One server means one address and one HTTPS certificate (made with mkcert and trusted once on the iPhone).
- The **cloud** is used only when the wearer speaks or asks: command audio goes to cloud speech-to-text, command text to a cloud language model, the records that match a memory question to the language model as context, and for "ask about what I see" one picture (not blurred) to the vision provider chain ([Decision 13 (cloud on request)](design.md#decisions)). The live stream never leaves the laptop.

**Time budget per picture** (estimates): detector about 100 ms, fingerprints about 40 ms, faces about 40 ms, the rest about 20 ms → about 4–5 pictures a second. The phone sends the next picture only after the answer to the previous one (one picture "in flight"), so pictures never pile up. The brain never lets slow work (files, models, the internet) block the live view.

## 2. Code folders

```text
src/zen_glasses/
├── config.py          # settings for the brain (from configs/app.yaml and environment variables)
├── data/              # SOP download, CORe50 and PODS lists, background filter, video → crops, splits, P×K sampler
├── models/            # backbones (ResNet-18, DINOv3, DINOv2), projection head, losses, miners, Embedder
├── train/             # the training runner, Optuna search, augmentation, run records
├── evaluate/          # Recall@K, MAP@R, bootstrap intervals, threshold, result tables, moved-item check
├── export/            # writes model packages to artifacts/; WiSE-FT weight blends (rung 6)
├── sagemaker/         # paid training jobs on Amazon SageMaker: packages, launcher, job script (Decision 11)
├── perception/        # detector, object matcher, faces, gallery, tracker, per-picture pipeline
├── memory/            # SQLite database, store, sighting and up-close rules, forget, 7-day keep
├── enrolment/         # teaching items and people
├── reminders/         # when reminders fire
├── assistant/         # speech to text (cloud, faster-whisper backup), fixed commands, cloud language model, simple rules, ask
├── video/             # video search
└── api/               # FastAPI app, pairing, REST routes, WebSockets, message shapes
    └── static/        # the pages: headset/, audience/, memory/, pair/ (plain HTML, CSS, JavaScript; headset has a web manifest)
configs/               # one YAML per training rung; app.yaml for the brain
notebooks/             # Kaggle and Colab notebooks: timing.ipynb, train_rung.ipynb (committed without outputs)
study/training-notebooks/ # code-by-code walkthrough of the training code, notebooks 00–12
app/app.py             # Streamlit lab app (from the prototype), for training only
tests/                 # tests, plus test_repo_hygiene.py
```

**Rules between folders**
- `api` is the only folder that knows about HTTP.
- `perception` never touches the database; `memory` never loads models.
- The training folders (`data`, `train`, `evaluate`, `export`, `sagemaker`) are never imported by the brain. The brain only loads finished model packages from `artifacts/`.
- `assistant/cloud.py` is the **only** code that talks to the cloud providers. `sagemaker/` is the **only** code that talks to AWS, only for training jobs and never for the live glasses.

**The small interfaces everything else uses** (exact types are settled in each spec):

```python
class Embedder(Protocol):  # models/embedder.py: pictures in, fingerprints out
    name: str  # "zen-ft" or "dinov3-frozen"
    dim: int

    def embed(self, crops: list[np.ndarray]) -> np.ndarray: ...  # (n, dim), L2-normalised


class PerceptionPipeline:  # perception/pipeline.py
    def process(self, frame: Frame) -> FrameResult: ...  # detections, faces, tracks
    def set_object_model(self, name: Literal["trained", "untrained"]) -> None: ...


class MemoryStore:  # memory/store.py
    def last_sighting(self, entity_id: int) -> Sighting | None: ...
    def people_seen_since(self, t: datetime) -> list[PersonSeen]: ...


class LiveForget:  # api/live_forget.py: no ID means everything; no report means it was not found
    async def forget(self, entity_id: int | None) -> ForgetReport | None: ...


class Assistant:  # assistant/service.py
    async def handle_text(self, text: str) -> Reply: ...
    async def handle_audio(self, audio: Path) -> Reply: ...  # the upload handler deletes audio
    async def set_cloud_enabled(self, enabled: bool) -> None: ...


class AskService:  # assistant/ask.py
    def ask(self, question: str, frame: Frame) -> Reply: ...  # shrinks to 1024 px, strips metadata
```

## 3. How the pages talk to the brain

**Basics**
- Address: `https://<laptop-ip>:8443`, local network only. Data is JSON. Times are UTC. Boxes are `[x1, y1, x2, y2]` scaled 0–1.
- **Pairing.** On the laptop, open `https://localhost:<port>` to see the code and QR code. Scan the QR code with the phone to open `/pair`. The page clears the code from the part of the address after `#`, sends it once in the body of `POST /api/pair`, saves the token and opens `/headset/`. If the scan fails, type the code on `/pair`. The brain also prints the code in its terminal as a backup. After 5 wrong six-digit codes in a row it prints a new one and refuses every code for 60 seconds. A code that is not six digits gets 422 and does not count. During the wait, the answer (401) has `Retry-After: 60`, even late in the wait. Pages that are already paired keep working. The token goes in `Authorization: Bearer <token>` for later requests or in `?token=` for the WebSocket address.
- **Before pairing,** the brain serves `GET /api/health`, `POST /api/pair`, the connect status and QR routes, and `GET` requests for the files in `PAGE_FILES` (`api/pages.py`). These files include `/css/fonts.css` and the four Barlow Semi Condensed `.ttf` files in `/fonts/`. The start page and its status and QR routes require a loopback address from the laptop and a `Host` header of `localhost:<port>`, `127.0.0.1:<port>` or `[::1]:<port>`. Other devices on the local network that open `/` are sent to `/pair`. The status and QR responses use `Cache-Control: no-store`. All other routes require a token. The headset page has no data without a token and opens `/pair` if its token is refused. Every connection must come from this laptop or a local-network address (private or link-local). An HTTP request may leave out `Origin`, but a WebSocket must send it. If it is sent, it must match the brain's own HTTPS address.
- FastAPI's `/docs` and `/openapi.json` need `Authorization: Bearer <token>`, so a browser cannot open them directly.
- Errors look like `{"error": {"code": "ENTITY_NOT_FOUND", "message": "No person or item called 'Omer'."}}`. Codes: `VALIDATION_ERROR`, `NOT_PAIRED`, `ENTITY_NOT_FOUND`, `NAME_TAKEN`, `CONFIRMATION_REQUIRED`, `FILE_TOO_LARGE`, `UNSUPPORTED_MEDIA`, `MODEL_NOT_READY`.

### 3.1 Requests (REST)

| Method and path | What it does | Requirement |
|---|---|---|
| `GET /` | Shows the start page on the laptop. Redirects other devices on the local network to `/pair` | `screen-connect-page` |
| `GET /home/home.css` · `GET /home/home.js` | Serves the start page's styles and script | `screen-connect-page` |
| `GET /api/connect/status` | On the laptop only, returns the code, code number, lockout, headset connection, laptop address, port and readiness checks | `screen-connect-page`, `security-pairing-code` |
| `GET /api/connect/qr.png` | On the laptop only, returns the pairing QR code as a PNG. Returns 404 if there is no local network address | `screen-connect-page`, `security-pairing-code` |
| `POST /api/pair` | Pairing code → token | `security-pairing-code` |
| `GET /api/health` | Which models are ready; database state | `reliable-demo-twice` |
| `GET /api/entities?type=person\|item` · `GET /api/entities/{id}` | List items and people; one in detail | `screen-memory-page` |
| `PATCH /api/entities/{id}` | Rename, change kind or lookalike group | `screen-memory-page` |
| `DELETE /api/entities/{id}?confirm=true` | Forget an item or person; returns the deletion report ([format](#forget)) | `forget-by-name`, `forget-delete-all` |
| `POST /api/enrolments` · `GET /api/enrolments/{id}` | Start teaching an item or person; check progress | `teach-start`, `teach-no-retraining`, `faces-learn-on-naming` |
| `GET /api/entities/{id}/last-seen` | Last sighting with snapshot | `where-last-seen` |
| `GET /api/sightings?entity_id&type&since&until&limit` | Sightings list | `screen-memory-page` |
| `GET /api/people/seen?since` | People seen live since a time, by default since local midnight | `faces-who-today` |
| `GET /api/did-i?entity_id&since` | Up-close events | `did-i-answer` |
| `GET /api/reminders` · `POST /api/reminders` · `PATCH /api/reminders/{id}` · `DELETE /api/reminders/{id}` | List, create, edit and delete reminders for items and people | `remind-on-item`, `remind-on-person` |
| `POST /api/assistant/chat` | A typed command → reply | `voice-push-to-talk`, `voice-fixed-commands` |
| `POST /api/assistant/voice` | Recorded audio (webm/ogg/wav/m4a, ≤ 15 s, ≤ 2 MB) → reply | `voice-speech-to-text` |
| `POST /api/assistant/listen` | Wake clip (WAV, ≤ 6 s, ≤ 2 MB) → wake status and a reply if there is a command. If local speech is missing or fails, returns `{"wake": false, "speech": "unavailable"}`. | `voice-wake-phrase`, `privacy-stays-on-laptop` |
| `POST /api/videos` · `GET /api/videos/{id}` · `GET /api/videos/{id}/last-seen?entity_id` | Upload a video, check progress, ask where an item was (off by default unless `video_search: true`) | `video-last-seen`, `security-upload-checks` |
| `GET /api/snapshots/{date}/{file}` | A snapshot picture | `where-last-seen` |
| `GET /api/settings` · `PUT /api/settings/object-model` | Read settings; switch trained/untrained | `mine-model-switch` |
| `PUT /api/settings/cloud` | Turn cloud use on or off | `ask-cloud-switch` |
| `GET /api/models` | Each model's name, who trained it, where it runs, threshold | `screen-audience-mirror` |
| `GET /api/training/summary` | Ladder results for the audience chart | `screen-audience-mirror` |
| `POST /api/admin/forget-everything?confirm=true` | Delete all memory. The page asks twice first ([format](#forget)) | `forget-by-name` |

**Task 308 requests.** All three assistant requests need pairing and return HTTP 200 on success.

- Chat takes `{"text": "Where are my keys?"}`. Text must be 1–500 characters after trimming.
- Voice takes one multipart file in `audio`. The brain checks `Content-Length` before reading
  the body. The [reply](#33-the-fixed-command-list) includes `heard` only for voice.
- The cloud switch takes `{"cloud_enabled": true}` or `{"cloud_enabled": false}`. The brain
  saves the switch and returns the same field.
- Voice returns HTTP 411 (`VALIDATION_ERROR`) for a missing length or chunked transfer,
  HTTP 413 (`FILE_TOO_LARGE`) when a limit is exceeded, and HTTP 415 (`UNSUPPORTED_MEDIA`)
  for unsupported or unreadable audio. See [audio limits](#34-limits).
- Invalid request fields, a malformed length or a form other than one `audio` file return
  HTTP 422 (`VALIDATION_ERROR`). A missing or invalid token returns HTTP 401 (`NOT_PAIRED`).
  A blocked origin or network returns HTTP 403 with the same code. Unavailable memory or a
  failure to store or remove the audio returns HTTP 503 (`MODEL_NOT_READY`).

The brain transcribes wake clips only on the laptop and drops them unless they start with “Hey Zen”.

**Object model settings**

Both requests need the pairing token. Send `{"object_model":"trained"}` or `{"object_model":"untrained"}` to
`PUT /api/settings/object-model`. It returns the same JSON. A missing slot returns `MODEL_NOT_READY` (HTTP 503)
and the current model stays active.

`GET /api/models` returns the active slot and the loaded object models. The active slot is `null` when no object
model is loaded. For example, with only the frozen model available, it returns

```json
{
  "object_model": "untrained",
  "models": [
    {
      "slot": "untrained",
      "name": "dinov3-frozen",
      "trained_by": "pretrained",
      "device": "cpu",
      "threshold": 0.75
    }
  ]
}
```

The example threshold is illustrative. The brain uses the value in each model's manifest.

**Face models at start-up**

In real mode the brain sets up item recognition, then loads the face models in a separate step.
YuNet `2026may` finds faces and SFace `2021dec` makes 128-number face fingerprints. Both are
pretrained models. We did not train them. They live in the git-ignored `artifacts/` folder.
The brain checks both files against pinned sizes and SHA-256 checksums before OpenCV opens
either one. The app never downloads them. At start-up, with memory open, the brain restores
valid saved fingerprints for the loaded SFace model.

`GET /api/health` reports the object detector and model slots under `models`. The
`face_detector` and `face_recognizer` fields both say `ready` only when both face models load.
Otherwise both say `not_loaded`. Items still work with faces off. Load errors stay in the
laptop's terminal. `detections` is `real` by default. For page work,
set `detections: fake` in `configs/app.yaml` or run with `ZEN_DETECTIONS=fake`. Then `detections` is `fake` and
the brain sends example detections without running models.

**Memory requests**

These routes need a pairing token. If the memory database is unavailable, they return 503
(`MODEL_NOT_READY`). A missing entity or snapshot returns 404 (`ENTITY_NOT_FOUND`). All API
responses carry `Cache-Control: no-store`, including errors.

A sighting returned by `last-seen` or `sightings` has this shape:

```json
{
  "id": 42,
  "entity_id": 12,
  "session_id": 3,
  "seen_at": "2026-11-29T08:12:00.000000Z",
  "confidence": 0.93,
  "box": [0.62, 0.55, 0.71, 0.88],
  "snapshot_url": "/api/snapshots/2026-11-29/1cbf95f87c9547d689c88e1344d0e58e.jpg",
  "other_entity_ids": [14],
  "model": "zen-ft",
  "video_offset": null
}
```

- `GET /api/entities/{id}/last-seen` returns `entity_id`, `answer` (text in the laptop's local time)
  and `sighting` (the most recent sighting, or `null` if there is none). For example, the answer
  can be "Last seen at 08:12 near the laptop."
- `snapshot_url` is `null` if forgetting a person removed that picture. The old address returns 404.
- `GET /api/sightings` returns `{"sightings": [...]}`, newest first. All filters are optional.
  `type` accepts `item` or `person`. `since` and `until` are inclusive ISO dates and times with a
  time zone, for example `2026-11-29T08:00:00Z`. `limit` defaults to 100 and accepts 1 to 500.
- `GET /api/people/seen` returns one entry per person seen live, most recently seen first.
  The optional `since` is inclusive and needs an ISO date and time with a time zone.
  Invalid values return 422 (`VALIDATION_ERROR`). If omitted, the brain uses midnight today
  in the laptop's time zone. The response gives the time used and the first and last sightings
  within that period, all in UTC.

  ```json
  {
    "since": "2026-12-01T22:00:00.000000Z",
    "people": [
      {"entity_id": 4, "name": "Sara",
       "first_seen": "2026-12-02T08:10:00.000000Z",
       "last_seen": "2026-12-02T09:42:00.000000Z"}
    ]
  }
  ```

- `GET /api/snapshots/{date}/{file}` returns `image/jpeg` with `X-Content-Type-Options: nosniff`.
  The date is a real UTC date in `YYYY-MM-DD` form. The file name is 32 lowercase hex characters
  followed by `.jpg`. The path must match a sighting and point to a regular JPEG file inside the
  snapshots folder.

`GET /api/health` reports `"database": "ready"` when memory is open and `"not_loaded"` otherwise.
Fake mode opens no database.

**Teaching requests**

Send `{"name":"My charger","type":"item"}` to `POST /api/enrolments`. The request can also include
`kind`, `track_id` and `add_to_existing`. A track ID selects a box in the connected headset's
latest processed picture. Without a track, the brain picks the box of that kind nearest the centre.
Without a kind, it uses the selected box's kind or the last word of the name with end punctuation removed.
`add_to_existing: true` adds examples to an existing item and keeps its name and kind. Earlier
examples are never replaced. An item keeps at most 50 close-ups (5 teachings); a request that would
pass 50 gives `VALIDATION_ERROR` (422) with a message saying to forget the item and teach it again.
By voice or typing, "this is <name>" for an existing item asks "Add views from here? Say yes or no.";
"yes" within 30 seconds adds examples, and anything else leaves the item as it was.

To teach a person, send `{"name":"Sara","type":"person"}`. Leave out `kind`. A `track_id`
selects a face in the latest headset picture. Without one, the brain picks the largest face
in the first picture with a face and follows it. It needs 10 clear pictures of that face
within 10 seconds. Each fingerprint must match the first at the face cutoff.
The brain saves all 10 together or saves none. Use `add_to_existing: true` to add
fingerprints to a person with that name.

The POST returns HTTP 202. It returns the same fields as `GET /api/enrolments/{id}`.

```json
{
  "id": "en_8f2",
  "status": "collecting",
  "message": "Keep the item in view and turn it slowly.",
  "collected": 0,
  "wanted": 10,
  "entity_id": null
}
```

Both routes need the pairing token and return `Cache-Control: no-store`. A name already in
use gives `NAME_TAKEN` (409), unless adding to the existing item or person is allowed.
An unknown enrolment or a missing item or person when adding examples gives
`ENTITY_NOT_FOUND` (404). Teaching already under way gives `VALIDATION_ERROR` (409).
A stale track, a mismatched kind or a `kind` field on a person request gives
`VALIDATION_ERROR` (422). Fake mode and missing recognition or memory give
`MODEL_NOT_READY` (503). Teaching a person without face models gives the same 503.

**Reminder requests**

Send `{"entity_id":12,"text":"Pack the charger"}` to `POST /api/reminders`. The ID can belong
to an existing item or person. The optional `repeat` field defaults to `false`.
The brain trims the text and accepts 1–280 characters.
The response is HTTP 201, with this shape:

```json
{
  "id": 21,
  "entity_id": 12,
  "text": "Pack the charger",
  "status": "pending",
  "repeat": false,
  "created_at": "2026-11-29T08:12:00.000000Z",
  "delivered_at": null
}
```

- `GET /api/reminders` returns `{"reminders": [...]}` in creation order. The optional
  `status` filter accepts `pending`, `delivered`, `dismissed` or `cancelled`.
- `PATCH /api/reminders/{id}` takes at least one of `text`, `repeat` or `status` and
  returns the updated reminder. Setting `pending` clears the delivery time. Explicit
  status wins when the same request changes `repeat`. Turning repeat on for a delivered
  reminder makes it pending. Turning repeat off for a pending reminder that already fired
  makes it delivered. Both repeat changes keep the delivery time.
- `DELETE /api/reminders/{id}` returns HTTP 204 with an empty body.

All routes need the pairing token and return `Cache-Control: no-store`. A missing item,
person or reminder gives 404 (`ENTITY_NOT_FOUND`). Invalid fields and `null` values in
requests give 422 (`VALIDATION_ERROR`). IDs are positive integers up to 2⁶³ − 1.
A missing database gives 503 (`MODEL_NOT_READY`).

#### Forget

Both requests need pairing and exactly one `confirm=true` in the address. A model's `confirmed` value is ignored.
Without it, nothing changes and the brain answers 409 with what it would delete:

```json
{"error": {"code": "CONFIRMATION_REQUIRED", "message": "Confirm before forgetting.",
  "details": {"name": "Omar", "type": "person",
    "counts": {"entities": 1, "fingerprints": 10, "sightings": 2, "reminders": 1, "files": 3,
      "other_sightings_without_picture": 1},
    "notice": "They may still be visible in pictures where the app did not recognise them. Snapshots are deleted at the first brain start after 7 days. Teaching close-ups are kept until their item is forgotten."}}}
```

With it, the brain answers 200 with what it really deleted:

```json
{"status": "finished",
  "counts": {"entities": 1, "fingerprints": 10, "sightings": 2, "reminders": 1,
    "other_sightings_without_picture": 1, "sessions": 0},
  "files": {"deleted": 3, "missing": 0, "left": 0},
  "notice": "They may still be visible in pictures where the app did not recognise them. Snapshots are deleted at the first brain start after 7 days. Teaching close-ups are kept until their item is forgotten."}
```

- `status` is `files_left` if files remain or the file clean-up failed. If the clean-up failed, every selected file counts as left.
- For an item, `notice` is `null`. For "forget everything", the question's `name`, `type` and `notice` and the report's `notice` are `null`.
- Other errors: 404 `ENTITY_NOT_FOUND`, 422 `VALIDATION_ERROR` (invalid ID), and 503 `MODEL_NOT_READY` (memory is not ready, or the database save failed).
- Forgetting a person removes their face fingerprints, sightings, reminders and every saved
  picture that lists them. It also removes them from live recognition. The question and report
  count their face fingerprints. If a teaching save has already passed its last cancellation
  check, forget waits for it and removes what it just saved.
- A picture received before or during a successful forget gets one empty `detections` answer. It causes no reminder, audience picture or sighting.
- If forget stops teaching that is collecting or saving pictures, the brain sends one `failed` update without a name. Asking for that enrolment then returns 404.

### 3.2 Live messages (WebSocket)

**`/ws/glasses?token=…`** (the headset page). Page → brain:

```json
{ "type": "hello", "device": "phone-headset", "mode": "headset" }
{ "type": "frame", "frame_id": 1042, "ts": 1794048000123, "jpeg_b64": "/9j/4AAQ…" }
{ "type": "tap", "track_id": 7 }
{ "type": "diag", "page": "ab12cd34", "t": 42, "event": "camera_start", "detail": "" }
{ "type": "rtc", "action": "offer", "viewer_id": "a1b2c3d4", "sdp": "v=0…" }
```

`diag` carries event names and technical status codes only, never pictures, audio, spoken or typed words, or names.
`page` is eight lowercase ASCII letters or digits. `t` is an integer from `0` to `86400000` in
milliseconds since page load. `event` is one of the [diagnostic event names](../src/zen_glasses/api/messages.py).
`detail` can be empty or use up to 60 characters from `[A-Za-z0-9 ._:/-]`.
The brain silently drops invalid diagnostics and logs up to 20 valid events per second per connection.

Brain → page:

```json
{ "type": "detections", "frame_id": 1042, "latency_ms": 212, "items": [
  { "track_id": 9, "entity_id": 12, "label": "Sara's bottle", "type": "item", "confidence": 0.93, "state": "confirmed", "box": [0.62, 0.55, 0.71, 0.88] },
  { "track_id": 10, "entity_id": null, "label": null, "type": "item", "confidence": 0.41, "state": "unsure", "box": [0.20, 0.55, 0.29, 0.88] },
  { "track_id": 7, "entity_id": 3, "label": "Omar", "type": "person", "confidence": 0.71, "state": "confirmed", "box": [0.41, 0.18, 0.58, 0.47] },
  { "track_id": 14, "entity_id": null, "label": null, "type": "person", "confidence": 0, "state": "unknown", "box": [0.20, 0.18, 0.29, 0.47] }
] }
{ "type": "reminder", "reminder_id": 21, "text": "Ask about the deadline", "trigger": { "id": 3, "name": "Omar" }, "speak": true }
{ "type": "heartbeat", "t": 1794048000123 }
{ "type": "enrolment", "id": "en_8f2", "version": 1, "status": "collecting", "collected": 0, "wanted": 10, "message": "Getting ready…", "hint": "preparing" }
{ "type": "assistant", "reply": "Last seen at 08:12 near the laptop.", "speak": true, "evidence": [{ "snapshot_url": "/api/snapshots/2026-11-23/8c1e.jpg" }] }
{ "type": "voice", "state": "listening" }
{ "type": "assistant", "reply": "You have no reminders.", "heard": "show reminders", "speak": true }
{ "type": "cloud", "state": "sending" }
{ "type": "assistant", "reply": "It looks like a digital multimeter.", "speak": true, "source": "cloud_vision", "trained_by": "pretrained" }
{ "type": "cloud", "state": "idle" }
{ "type": "cloud", "state": "unavailable" }
{ "type": "error", "code": "MODEL_NOT_READY", "frame_id": 1042, "message": "Object recognition is not ready." }
{ "type": "error", "code": "BUSY", "frame_id": 1043, "retry_ms": 250, "message": "The brain is busy. Send the next picture." }
```

- The headset gets a heartbeat every second. `t` is the server time in Unix milliseconds.
  Each frame reply gives its `frame_id`. A malformed frame with no valid integer ID gets
  `frame_id: null`. A `BUSY` reply gives the retry delay in milliseconds.
- Each socket has one writer with bounded queues. A write still waiting after five seconds
  closes the socket. Waiting teaching updates can be replaced by a newer status.
- `cloud` messages drive the "sending to cloud" sign. The `state` is `sending`, `idle` or `unavailable`. The headset receives the state alone.
- Clip and typed commands return an HTTP reply to the wearer. Their live `assistant` copies go to
  audience pages. A streamed command sends an `assistant` reply to the headset over this socket
  and an audience copy with the usual reply and evidence fields. Only the headset copy includes
  `heard`, the words the speech model recognised for the command.
- Local voice states are `listening`, `thinking`, `idle`, `restarting` and `unavailable`.
  The headset can stop reading its current reply when it receives `listening`.
- The `items` list holds items first, then faces with `type: "person"`. When at least one person
  is taught, recognition makes fingerprints for at most the 5 largest faces in a picture.
  A name needs 3 matching pictures in a row at or above `face_threshold` (0.363 in
  `configs/app.yaml`). The starting cutoff has only been checked live with one taught person.
  A confirmed person has a `label`, an `entity_id` and a confidence score. An unknown face
  has `label` and `entity_id` set to `null` and `confidence` set to 0.
- The `kind` field gives the detector word for an item and is `null` for a person.
  An item with state `everyday` comes from the pretrained detector and has its detector confidence,
  no label or entity ID, and no fingerprint, sighting or reminder.
- Item teaching stays `collecting` with the `preparing` hint while the detector readies a new
  word. The view keeps using the old words. The item idle clock waits. Other hints are
  `too_small`, `blurry`, `same_view`, `lost` and `two_items`.
- Teaching goes from `collecting` to `saving` after ten clear item close-ups or ten face
  fingerprints. It becomes `learned` when the save succeeds and recognition is updated.
  The message includes `collected` and `wanted`, and includes `entity_id` once learned.
  `hint` is omitted when there is no hint. Each status has a `version` starting at 1 and
  increasing when it changes. A snapshot can repeat the latest version.
- A clear same-track return within 0.6 seconds can continue when its box overlaps the last one.
  After a longer gap, crossing, new track or reconnect, two pictures must match the item
  before collection continues once there is a kept close-up to compare. Item teaching fails
  after 30 seconds without a new close-up, after three minutes total, on cancel or on a save error.
- A headset disconnect pauses item collection for up to ten seconds and within the
  three-minute limit. Only the current connection can add pictures. A new connection
  immediately gets the latest status for the current attempt, or for the attempt that
  ended within the past 30 seconds. If the reconnect window ends, the status is `failed`
  with "The headset disconnected. Try again." An item save already committing can finish.
  Face teaching still fails on disconnect, after ten seconds or when the face is lost.

- The headset gets reminders after its detections for the picture, oldest reminder first.
  The trigger gives the confirmed item's or person's ID and name. A reminder can fire after at
  least 3 matching pictures in a row, once one second has passed since the first. The brain
  checks that the reminder is still waiting just before it sends it. It schedules a delivery save
  only after the headset send succeeds.
- A repeating reminder stays pending. Once sent, it waits for a gap of at least five minutes
  between confirmed pictures. On restart the clock for that gap starts when the brain
  starts. Each delivery save checks the reminder's revision, which changes with each edit.
  A failed save is tried again with a later picture and on close.

**`/ws/audio?token=…`** (the headset microphone). This socket uses the same pairing token and
HTTPS origin check as `/ws/glasses`. The phone sends a text message first.

```json
{ "type": "hello", "rate": 16000, "format": "pcm16le", "frame_ms": 20 }
```

Each binary message carries 320 samples of mono, signed 16-bit little-endian PCM at 16 kHz.
That is 640 bytes for 20 ms. The phone can also send these text messages.

```json
{ "type": "talk" }
{ "type": "speaking" }
{ "type": "quiet" }
```

`talk` opens the next command. `speaking` and `quiet` track when the phone reads a reply.
The brain closes a second audio socket with code 4409. It closes an invalid hello, frame or
control with code 1003. If local voice is unavailable, it announces `unavailable` and closes
the audio socket with code 1013 so the page can use the clip routes. Voice states and replies
travel on `/ws/glasses`.

**`/ws/audience?token=…`** (the audience page) gets the same messages, plus:

```json
{ "type": "frame_preview", "frame_id": 1042, "jpeg_b64": "…" }
{ "type": "cloud", "state": "sending", "jpeg_b64": "…" }
{ "type": "log", "ts": "2026-11-23T10:05:10Z", "line": "Sighting: Sara's bottle (0.93) near laptop" }
{ "type": "metrics", "fps": 8.0, "latency_ms_p50": 88, "object_model": { "name": "zen-ft", "trained_by": "us" } }
{ "type": "assistant", "reply": "You saw Omar and Sara.", "speak": true, "source": "cloud_language", "trained_by": "pretrained" }
{ "type": "rtc", "action": "offer", "sdp": "v=0…" }
{ "type": "heartbeat", "t": 1794048000123 }
```

To keep Mission Control smooth without sending video off the local network, `/ws/audience` and `/ws/glasses` relay local-only (`iceServers: []`) WebRTC `rtc` signals with server-assigned viewer IDs so the iPhone streams live H.264 video directly to the laptop browser (~30 fps). If peer-to-peer UDP is unavailable, the audience requests `fallback`, the headset sends raw binary JPEG frames on `/ws/glasses` (≤ 25/s), and the brain forwards the latest binary frame immediately to fallback viewers without base64 or AI delay. Once WebRTC or binary preview is active for a viewer, redundant base64 `frame_preview` JSON messages are skipped for that viewer while `detections` and `metrics` continue normally. Idle audience sockets receive a `heartbeat` every 2 seconds so silent pauses do not trigger reconnects. WebSocket `permessage-deflate` is disabled so JPEGs are not re-compressed.

An ask's `cloud` message carries the exact JPEG in `jpeg_b64` only on `/ws/audience`.
The audience shows it alongside the answer and clears the preview after a short time.
`Assistant` messages use `cloud_language` for cloud-written memory answers and `cloud_vision`
for answers about the current view. Both carry `trained_by: "pretrained"`.

Each audience page receives reminders after the headset sends them successfully. On each turn
it sends its latest waiting teaching status, then its latest waiting picture batch, then its
oldest waiting reminder. A batch includes detections, a preview and metrics when available.
The page keeps up to 20 waiting reminders and drops the oldest waiting one when full. An
edit or deletion clears that reminder's queued copies. A send that already started can
finish. Each page sends at its own speed.

In real mode, `latency_ms` measures the time from receipt of a picture until its result is ready.
The audience gets `metrics` about once a second while pictures are being processed. FPS counts completed pictures.
The median latency and the model used travel with the same detection and preview update. Fake mode sends no metrics.

### 3.3 The fixed command list

The cloud language model may only pick one of these; its choice is checked on the laptop before anything runs. The simple rules produce the same commands.

When `cloud_enabled` is on, typed and clip commands can send their text and the fixed command
list to Groq, then to Gemini if Groq is unavailable. The brain checks the result on the laptop.
The word rules take over if the providers are unavailable, the 5-second window ends or the
chosen command fails its checks. Explicit view questions are recognized by the existing word
rules so a model suggestion alone cannot send a picture. The rules also skip everyday remarks
such as "this is great" when looking for a person's name.

Cloud clip speech-to-text uses Groq Whisper, then faster-whisper on the laptop. Command and
vision model names are set in `configs/app.yaml`. Adapter tests use mocked HTTP requests.

| Command | Details | Asks for a "yes" first? |
|---|---|---|
| `name_this` | `name`, `type: person\|item`, `kind?` | No |
| `add_reminder` | `name` (the trigger), `text` (≤ 280 characters), `repeat?` | No |
| `where_last_seen` | `name` | No |
| `who_did_i_see` | `since_minutes?` (default: since midnight) | No |
| `did_i` | `name`, `since_minutes?` | No |
| `list_reminders` | `status?: pending\|delivered` | No |
| `forget` | `name`, `confirmed` | **Yes** |
| `ask_about_view` | `question` (≤ 300 characters) | No |

`ask_about_view` uses the latest valid picture from the headset stream. The brain holds it in
memory until a new picture arrives or the headset disconnects. It shrinks the longest side
to at most 1024 pixels and removes metadata by encoding a fresh JPEG. An explicit ask can
send the question and JPEG at most once every three seconds. The same picture can go to
Groq if Gemini is unavailable within the eight-second answer window. Vision providers get
**no tools**. The brain shows and speaks the answer. The ask creates no files or database rows.

Task 310 will check up-close events for `did_i`.

For voice or typing, `forget` asks before deleting. Within 30 seconds, the rules accept `yes`,
`yes please`, `yes delete it`, `yes, delete it` or `confirm` as a clear yes. The rules check
confirmation before trying the cloud language model. Any other text cancels the pending
deletion. `no`, `no thanks`, `cancel` and `stop` get a cancellation reply. Other text is handled
as a new command. The brain ignores the model's `confirmed` value. "Forget everything" points
the wearer to the memory page.

"Cancel this teaching", "stop this teaching", "cancel teaching", "stop teaching" and
"stop learning" cancel the item attempt active when the command began. Bare "cancel"
and "stop" work while collecting or preparing, with no delete confirmation pending.
The cancel rule can run while another command is still being understood.

For memory questions, both providers get the same fields when called. They get the question
and only the names and local dates or times from the matching sightings. `where_last_seen` sends the name, date and time
of the last sighting. `who_did_i_see` sends each matching person's name and the times they were
first and last seen in the requested period. The cloud gets no local answer sentence, nearby
names, snapshots or URLs. The app uses the local sentence when the cloud is unavailable or
its answer fails the checks. Sending snapshots waits for the team lead's answer to
[Decision 19, question 1](design.md#decisions).

Both command routes return `reply`, `speak`, `command`, `path`, `confirm` and `evidence`.
`path` records whether a command came from the cloud, the local language model or the rules.
`command` can be `null` when no command was found. `path` can be `null` if speech ends before
command selection. `evidence` can hold a snapshot URL for the page. A cloud-written memory reply
adds `source: "cloud_language"` and `trained_by: "pretrained"`. The voice HTTP reply includes
`heard`, the recognised text or `null` if there was none. Streamed replies carry the recognised
command in `heard` on the headset socket. Logs contain no transcript text.

### 3.4 Limits

| What | Limit |
|---|---|
| Pictures from the headset | ≤ 8 per second by default (configurable 1–15), one in flight, ≤ 2 MB and ≤ 12 megapixels each; binary preview fallback ≤ 25 per second |
| Clip audio | ≤ 15 s, ≤ 2 MB |
| Streamed audio | One paired socket, 640 bytes per frame, about 1 s waiting in the brain, 12 s of speech per segment |
| Local command model | Timeout 2 s, then the simple rules |
| Typed message | ≤ 500 characters |
| Video upload | ≤ 200 MB, ≤ 2 minutes |
| Ask about what I see | ≤ 1 every 3 s; question ≤ 300 characters; picture ≤ 1024 px; answer timeout 8 s |
| Cloud language model | 5 s across Groq and Gemini, then the word rules or a local memory answer |
| Cloud speech-to-text | Timeout 5 s, then faster-whisper on the laptop |
| Headset connections | 1 (a second one is refused); audience pages ≤ 3 |
| Live connection check | The brain sends a ping (a small "are you there?" message) every 2 s and closes the connection if no answer comes within 2 s. It closes it at once, without waiting for a secure goodbye that a lost phone cannot send. In a test on one laptop, this freed a frozen headset's place in 4 s instead of 34 s. Not tested on a phone yet |

Real pictures must be JPEGs. The brain checks their dimensions from the JPEG header before decoding the pixels.
A broken JPEG gets `UNSUPPORTED_MEDIA` and an oversized picture gets `FILE_TOO_LARGE`. A picture received
during processing is dropped with an error.

Voice uploads require one non-negative whole number in `Content-Length`. The limit is 2 MB
plus 16 KB for multipart framing, checked before reading the body. The first bytes of the
file identify WebM, Ogg, WAV or M4A. The file name and its content type do not decide
the format. The brain saves a private copy as `audio.<type>` in a random folder under
`data/voice-tmp` by default. It deletes the copy and folder after each request, even on failure
or cancellation. It removes any leftovers at startup.

The brain uses the PyAV decoder, installed by `make setup`, to check the 15 s limit before every
transcription with or without the laptop model, and refuses audio it cannot read. Speech uses the cloud first when enabled and
usable, then tries the laptop if the call fails, times out or returns an invalid result. The
brain uses faster-whisper from `voice_whisper_dir` if the folder exists. With `voice_stack: local`,
the clip backup loads when a clip needs it. Before loading, the brain checks the sizes and
SHA-256 hashes of the four model files against
`Systran/faster-whisper-small` revision `536b066` and refuses to load a model that differs. The app never
downloads the model. The pinned revision was downloaded on 3 December 2026 with all four hashes
checked, and the results are recorded in the [live voice check](quick-tests/voice-live-check.md).
The laptop model runs in English with one guess per word to be faster.
`GET /api/health` reports whether the laptop clip model is configured. The live worker reports
its readiness over `/ws/glasses`.

Command picking and memory answering each get a separate 5-second window. A memory
question uses the local sentence when the provider chain fails or times out.

#### Local voice worker

With `voice_stack: local` (the default), the brain starts a separate process after startup
when the local model files are present. Use `voice_stack: clips` to keep the clip routes.
The brain keeps about one second of waiting frames and counts dropped frames when it has
to make room. A failed worker is restarted with fresh queues after 1, 2, 4 seconds and so on,
up to 30 seconds. It sends a heartbeat each second. The brain restarts it after five seconds
without one. A result must match the current worker, connection and command, and arrive
before the command expires.

Silero finds stretches of speech. It keeps up to a second of audio before speech, ends a stretch
after 0.6 seconds of silence, and caps speech at 12 seconds. Parakeet transcribes the stretch.
If the opening only sounds close to the wake phrase, faster-whisper checks the same audio with
the “Hey Zen” hint and half a second of silence on each side. The wearer can say a command with
the wake phrase or start the next stretch of speech within seven seconds. A tap opens the next
command without a wake phrase. While the phone speaks, the worker still checks for wake phrases.
A wake or tap sends `listening` so the phone can interrupt its own speech.

The worker discards background speech and keeps audio in memory. Qwen proposes one fixed
command from the text. The brain checks the proposal and uses the rules if needed. Memory
answers use the existing local templates. An explicit Ask about what I see can send the
question text and one picture to the vision providers when the cloud switch is on. Deleting
still requires a spoken yes. Commands other than asks get one database log row. The terminal
shows the stage durations in milliseconds.

##### Local voice models

All are pretrained. The model paths are in `configs/app.yaml`. Revisions, licences and file hashes were checked when downloaded (2026-12-04). The brain
loads local files only. The sherpa-onnx keyword-spotter model was downloaded and measured but is
not used (see the 409 spec, FR-003).

| Folder or file | Source | Revision | Licence | File SHA-256 |
|---|---|---|---|---|
| `artifacts/parakeet-tdt-0.6b-v2` | [mlx-community/parakeet-tdt-0.6b-v2](https://huggingface.co/mlx-community/parakeet-tdt-0.6b-v2), converted from [NVIDIA Parakeet](https://huggingface.co/nvidia/parakeet-tdt-0.6b-v2) | `8ae155301e23d820d82aa60d24817c900e69e487` | CC-BY-4.0 (attribution: NVIDIA, Parakeet TDT 0.6B v2) | `model.safetensors` b958c37a6baa6874a279108755c8f2818e27bf647d72d54800a234a421341dfe (2,471,559,904 bytes) |
| `artifacts/qwen3-4b-instruct-2507-4bit` | [mlx-community/Qwen3-4B-Instruct-2507-4bit](https://huggingface.co/mlx-community/Qwen3-4B-Instruct-2507-4bit) | `50d427756c6b1b2fe0c0a10f67fbda1fc8e82c1b` | Apache-2.0 | `model.safetensors` 2a73c6c248601ab904e035548abd8e6abb65ea27dcb5f342fb0a8910eb44173f (2,263,022,417 bytes; matches the Hub's LFS hash) |
| `artifacts/silero-vad/silero_vad.onnx` | [sherpa-onnx ASR model release](https://github.com/k2-fsa/sherpa-onnx/releases/tag/asr-models) | release asset `silero_vad.onnx` (2025-07-11) | MIT | 9e2449e1087496d8d4caba907f23e0bd3f78d91fa552479bb9c23ac09cbb1fd6 (643,854 bytes; matches the release's published digest) |
| `artifacts/whisper-small` | [Systran/faster-whisper-small](https://huggingface.co/Systran/faster-whisper-small) | `536b0662742c02347bc0e980a01041f333bce120` | MIT | `WHISPER_SMALL_FILES` in `assistant/speech.py` |

### 3.5 Hand-overs between the training side and the brain

| What | From → to | Shape |
|---|---|---|
| Model package | `export` → brain | `artifacts/<name>/manifest.json`: name, kind, trained_by, dim, threshold, weights, weights_sha256, source_run, created_at |
| Results summary | `evaluate` → brain, report | `results/ladder_summary.csv` has the columns `rung, test_set, metric, value, ci_low, ci_high, run, ci_low_pictures, ci_high_pictures, trained_by, products, queries` in that order. The first interval draws whole products or items. |
| Split files | `data` → `train`, `evaluate` | `splits/<dataset>_v<k>/<split>.txt`, one picture path per line |
| Run records | `train` → everyone | `runs/<run>/metadata.json`: config, seeds, commit, versions, device, split hashes |

## 4. What the brain stores

Memory uses one SQLite file, `data/zen.db`, on the demo laptop only. The `data_dir`
setting in `configs/app.yaml` changes its folder. Times are stored as UTC text with microseconds.
**Back up the memory data before first start with this version.** Older code cannot open
database version 7, which adds `app_setting` and `command_log`.

| Table | Holds | Key columns |
|---|---|---|
| `entity` | An item or person known to the brain | name (1–60 characters), Unicode name key (unique across capitals), type (person/item), kind, detector prompt, lookalike group |
| `capture_session` | One connection that successfully saved a sighting; deleted at start when none of its sightings are left | device (up to 100 characters from hello), mode, start, end |
| `sighting` | One sighting | entity, session, time received by the brain, confidence, box, snapshot file (or a `removed/<id>` marker if forget deleted the picture), model, optional video offset |
| `sighting_other` | Other known entities seen in the same picture | sighting, entity, position (nearest box centre first) |
| `example` | An item's close-up and a fingerprint made by one model | entity, close-up file, model name, model key, fingerprint |
| `face_example` | A taught person's face fingerprint | `id`, `entity_id`, `model_key`, `fingerprint` (128 little-endian 32-bit floats, 512 bytes), `created_at` |
| `entity_counter` | The highest entity ID used, so IDs are never reused (database version 4). It is kept after "forget everything" | last ID |
| `reminder` | A note triggered by recognising an item or person | entity, text (1–280 characters), status, repeat, created at, delivered at, revision |
| `app_setting` | The saved cloud switch | `key`, `value` |
| `command_log` | Command results, up to 1,000 rows. The oldest rows are dropped. "Forget everything" clears the log and keeps the switch. | `id`, `at`, `command`, `path`, `ok`. The words spoken or typed are never stored here. |

The cloud switch starts from `cloud_enabled` in `configs/app.yaml`, which defaults to `true`.
`ZEN_CLOUD_ENABLED` overrides that file and accepts `true` or `false` in any case, or `1` or `0`.
Once `PUT /api/settings/cloud` saves a value in `app_setting`, that value takes precedence and
survives a restart.

Live saving records confirmed items and people that already exist in `entity`. A person's
sighting uses `sface` as its model. Each sighting gets its own whole-picture JPEG and lists the
other confirmed items and people in the picture. The first successful sighting creates the
session row. The end time is written after any in-progress save once the headset disconnects.
Uploaded videos only look for items. They never learn, name or save people.

Deleting an entity also deletes its rows in `example`, `face_example`, `reminder`, `sighting`
and `sighting_other`. Forget saves all its database changes in one transaction, then deletes
the files. Any files left are never shown, and are tried again at each start.
It also removes the empty close-up folders of forgotten entities. The database never stores the cloud API key.

At startup the brain takes an exclusive lock on the data folder, checks and migrates SQLite, then
deletes sightings older than seven days and their snapshots. It removes generated snapshots and
close-ups that have no row. Files that could not be removed are retried at the next start. A brain
that runs for more than seven days keeps older sightings until it restarts. Teaching close-ups
are kept until the item is forgotten.

Each 256 × 256 teaching JPEG has one row per model key. The key identifies the verified weights and
inference settings. Fingerprints are saved as little-endian 32-bit floats. At startup the brain
uses valid fingerprints made with the loaded key and rebuilds missing or damaged ones from the
JPEG. It skips unreadable close-ups and reports counts. It replaces old keys for a loaded model
name only when it can save current fingerprints for every close-up of that item.

Teaching a person saves fingerprints in `face_example` and creates no face close-up.
The model key is the SFace file's SHA-256 checksum. If SFace changes, people need to be taught
again because there are no teaching pictures to rebuild their fingerprints from.

Reminder deliveries use the same single worker as sightings and enrolments. A delivery can
wait behind a sighting. Sightings are skipped when the worker is busy. An edit waits behind
a submitted delivery and uses the last successful send time if writing that delivery failed.
Only the brain sets `delivered`. A reminder ID is never reused after deletion.

Later tasks add these tables:

| Planned table | Holds |
|---|---|
| `upclose_event` | "Held up close" evidence, with entity, start, time logged (after 2 s), area share and snapshot file. Task 310 must add these to forget |
| `video_job` | Session, stored file (generated name), status and frames done |
| `model_artifact` | Model name, kind, who trained it, threshold and checksum |
| `command_log`, `app_setting` | Handled commands (no transcript) and settings such as `object_model`, `retention_days = 7`, `upclose_area_share = 0.15` and `cloud_enabled` |

Version 7 already creates `command_log` and `app_setting`. Task 308 saves the cloud switch in
`app_setting`. The other settings in the planned row are future work.

**Files**

```text
data/                               # never committed
  zen.db                            # the memory
  .memory.lock                      # held by the running brain
  snapshots/YYYY-MM-DD/<uuid>.jpg   # whole-picture sightings (≤ 640 px)
  examples/<entity_id>/<uuid>.jpg   # private 256 × 256 teaching close-ups
  videos/<uuid>.mp4                 # future: videos (deleted after processing)
artifacts/                          # model packages for the brain (never committed)
  zen-ft/  dinov3-frozen/  sface/  yunet/
datasets/                           # training and test data (never committed)
splits/                             # committed: split lists (small text files)
```

File names are always generated, never taken from what a user typed or said.

## 5. Screens

Screen design follows the "System" section of the [design](design.md#system). Stills are approved by the team lead before code, and made with the `impeccable` skill.

| Page | Device | Used by | Requirement |
|---|---|---|---|
| `/headset` | iPhone in the VR box (Home Screen web app) | Wearer | `screen-stereo-view`, `screen-cards-steady`, `voice-push-to-talk` |
| `/audience` | Projector | Presenter, TA | `screen-audience-mirror`, `mine-model-switch` |
| `/memory` | Laptop browser | Wearer, presenter | `screen-memory-page`, `video-last-seen`, `forget-by-name` |
| `/` (start page with pairing QR code and phone status) | The laptop itself only, at `https://localhost:<port>` | Team lead | `screen-connect-page`, `security-pairing-code` |
| `/pair` | Any | All | `security-pairing-code` |
| Lab app (Streamlit) | Laptop | Team lead | `train-learning-animation` |

### 5.1 Headset page

```text
┌──────────────────────────────┬──────────────────────────────┐
│ ● camera on        4.1 fps   │ ● camera on        4.1 fps   │
│        ╭───────────────╮     │        ╭───────────────╮     │
│        │ Sara's bottle │     │        │ Sara's bottle │     │
│        ╰───────┬───────╯     │        ╰───────┬───────╯     │
│            ┌───┴───┐         │            ┌───┴───┐         │
│            │ 🍶    │         │            │ 🍶    │         │
│            └───────┘         │            └───────┘         │
│  ╭─────────────────────────╮ │  ╭─────────────────────────╮ │
│  │ 🔔 Pack the charger     │ │  │ 🔔 Pack the charger     │ │
│  ╰─────────────────────────╯ │  ╰─────────────────────────╯ │
└──────────────────────────────┴──────────────────────────────┘
        left eye                        right eye
```

- **The picture, like a Cardboard viewer** (Decision 15 (headset view like Cardboard)): both eyes show the same camera picture, each centred on its **lens**, not on its half of the screen. The lenses are about 60 mm apart, while the half-screen centres of a 147 mm-wide phone are about 74 mm apart, so centring on the halves gives a double image. The picture is shown at about true size inside a dark border: the camera sees about 68° × 42°, less than the box shows (about 80° per eye), and stretching it to fill would make the world move wrongly as the head turns.
- **Eye spacing:** a setting (60 mm to start) saved on the phone; set once before the phone goes in the box. `?mono=1` shows one full-screen view for testing in the hand.
- **Centre dot:** a small dot in the middle of each eye. "This is…" teaches the thing nearest it (`teach-start`).
  If the requested kind never appears, teaching a new item can use a detected object on or near the dot while keeping the name you gave it.
- **Start:** one tap in the hand asks for the motion sensor and then the camera, and keeps the screen awake if the phone allows it. If motion is refused, the page says so and cards stay on. Hiding or closing the page stops the camera and the connection. Showing it again restarts them.
- **Pictures:** one waits for its answer at a time, and they start at least 250 ms apart. An error also lets the next one go. Each is a JPEG, at most 640 px on its longer side. Stereo needs the rear camera. Mono can also use a laptop webcam.
- **Cards** are drawn in the same place in both eyes. They glide between answers. A turn faster than 60° per second (a starting value, not tested yet) hides them at once. They come back only with the answer to a picture taken after the turn (`screen-cards-steady`). An error or a lost connection also hides them.
- **Label card:** above the box, name only (scores are for the audience page). **Not sure:** a small grey card. Only the unsure item nearest the dot gets one. **People:** no box or card until task 307, and never for an unknown face.
- **Reminder card (task 404):** until then, this page cannot show reminders, but the brain still marks them as sent. When built: bottom centre, bell icon, stays 6 s, read aloud. **Reply card:** same place, with a snapshot when there is one. **Cloud answer:** same place, with a cloud icon and "cloud model".
- **Top chips:** "● camera on" (always), connection state, frames per second, and "☁ sending" only while a picture goes to the cloud.
- After 10 minutes: "10 minutes so far. Take a short break."
- Inside the box the screen cannot be touched directly. **Push to talk** is a tap anywhere (most VR boxes have a button that taps the screen) or a Bluetooth clicker if the box has no button. Say "yes"/"no" to confirm; tapping a box is done on the memory or audience page.
- **Lens correction** (pre-bending the picture against the lens, as the Cardboard SDK does) is added only if the phone streaming quick test shows discomfort without it.

| State | What the wearer sees |
|---|---|
| Set up (before the box) | Eye-spacing slider with two crosses to line up; on iPhone, one tap to allow the motion sensor |
| Connecting | Top chip "Connecting…" |
| Models loading | "Getting ready…" |
| Streaming | Camera + cards |
| Reconnecting | Top chip "Reconnecting…"; cards hide at once. The page tries again 1 s after each failed try. After 5 s it says "Lost the laptop. Check Wi-Fi." or "Another headset may be connected.", and keeps trying |
| Listening / thinking | Pulsing mic ring / three-dot card |
| Asking the cloud | "☁ sending" chip + three-dot card |
| Cloud unavailable | "I can't reach the cloud right now." Everything else keeps working |
| Phone upright (stereo) | "Turn the phone sideways." |
| Camera or brain error | Plain words, such as "Allow the camera in your browser, then press Start." |

### 5.2 Audience page

```text
┌──────────────────────────────────────────────┬──────────────────────────────┐
│  WEARER'S VIEW (mirror)                       │ MODEL                        │
│  ┌──────────────────────────────────────┐    │ ◉ Trained by us (zen-ft)     │
│  │  [Sara's bottle 0.93]                 │    │ ○ Pretrained DINOv3 (frozen) │
│  │  [— 0.41 not sure]   [— 0.38]         │    │ threshold 0.62               │
│  │  [Omar 0.71]                          │    ├──────────────────────────────┤
│  └──────────────────────────────────────┘    │ LIVE LOG                     │
│  fps 4.2 · latency p50 230 ms                 │ 10:05:10 Sighting Sara's     │
├──────────────────────┬────────────────────────┤   bottle (0.93) near laptop  │
│ REMINDERS            │ ASSISTANT              │ 10:05:12 Reminder → Omar     │
│ pending 2 · fired 1  │ "where are my keys?"   ├──────────────────────────────┤
│                      │ → Last seen 08:12 …    │ LADDER RESULTS (Recall@1)    │
│                      │ [Yes] [No] (confirm)   │ ▇▇▇▇▇▇▇▇ rung 0…8            │
└──────────────────────┴────────────────────────┴──────────────────────────────┘
```

- Every detection shows its score; "not sure" shows "—" and the score.
- The model panel always says **trained by us** or **pretrained**; the switch changes labels from the next picture.
- During an ask, it shows **exactly the picture that was sent** next to the answer, and a "cloud: on / off" toggle.

### 5.3 Memory page

A list of items, people and reminders on the left. On the right: the selected thing's last sighting and snapshot, a timeline (filter by day and type), its reminders (edit, delete), video upload, and an ask box with a microphone. Forget opens: "Delete everything about Omar? This can't be undone.", with the counts and, for a person, what may remain. It has a red **Delete** button, and then shows the report.

### 5.4 Look and wording

The look is [Decision 22 (helmet look and one-scan connect)](design.md#decisions), from the approved stills.

| Look | Value |
|---|---|
| Ground and glass | Ink `#07090C`; glass strips `#0A0D12` at about 72% opacity, 18 px background blur, a 1 px light edge (`#FFFFFF2E`) |
| Colour, each with one meaning | Pink `#FF3B6B` only for the wearer's own things; amber `#FFB020` for "not sure"; red `#FF453A` for saving (tally); green `#2EE6A8` for "ready" or "connected". Never colour alone: line style and text too |
| Lines | Solid = sure, dashed = not sure; white corner brackets with the kind on everyday objects; a small centre dot in each eye |
| Text | Barlow Semi Condensed, numbers with equal widths; headset text at least 13 px inside each eye, with a soft dark shadow over the camera picture |
| Confidence | Five ticks plus the number, and "ours" or "pretrained" beside every name |
| Motion | Cards are smoothed, fade in over about 150 ms and hide while the head turns fast; no flashing or bouncing |

| Situation | Text |
|---|---|
| Where, found / never | "Last seen at 08:12 near the laptop." / "I haven't seen your passport yet." |
| Did I, found / not | "I saw your medicine held up close at 08:14." / "I didn't see your medicine held up close today." |
| Did I (task 310 pending) | "I can't answer that yet." |
| Ask with no live picture | "I can't see anything yet." |
| Asking again within three seconds | "One moment, I'm still looking." |
| Who | "Today you saw Omar at 10:05 and Sara at 13:40." |
| Who (task 308, most recent first) | "Today you saw Sara at 13:40 and Omar at 10:05." |
| Nobody seen | "I haven't seen anyone you taught me today." |
| Learned | "Got it: this is Omar." |
| Teaching starts | "Keep the item in view and turn it slowly." / "Keep the face in view." |
| Forget | "Delete everything about Omar? This can't be undone." For a person, also: "They may still be visible in pictures where the app did not recognise them. Snapshots are deleted at the first brain start after 7 days. Teaching close-ups are kept until their item is forgotten." |
| Forget cancelled / forget everything | "OK, nothing was deleted." / "Use the memory page for that." |
| Speech unavailable / no words recognised | "I can't understand speech right now. You can type instead." / "Sorry, I didn't catch that." |
| Not understood | "Sorry, I can: learn something, remind you, find something, tell you who you saw, check if you did something, list reminders, forget, or answer a question about what you see." |
| Ask with cloud off, unavailable or timed out | "I can't reach the cloud right now." |
| Cloud off or unreachable (task 308) | Use the word rules and local memory replies. |

Every spoken reply is also shown as text.

## 6. Privacy and safety measures

What leaves the laptop, and what never does:

| Data | Leaves the laptop? | Protection |
|---|---|---|
| Camera pictures | The live stream: no. One picture (not blurred) on an explicit ask | Secure WebSocket, pairing; event snapshots kept 7 days; teaching close-ups kept until the item is forgotten ([Decision 20](design.md#decisions)) |
| Audio | To cloud speech-to-text, only when cloud is on | Deleted on the laptop right after it becomes text; faster-whisper when cloud is off |
| Task 409 stream and command text | The question text from an explicit view ask can go with its picture | The worker keeps audio and other commands local. The headset gets the recognised command. Terminal output gives timings. |
| Audio in task 308 | Only to Groq's `whisper-large-v3-turbo` when the switch is on and the client is usable. | Temporary audio is deleted after the request, even on failure. The laptop backup needs its local faster-whisper model. |
| Command text | To the cloud language model, only when cloud is on | The text and the command list; provider terms read first |
| Command text in task 308 | The switch must be on and the language model must be usable. | Transcripts stay out of logs. |
| Sightings, snapshots | Only the records that match a memory question, to the cloud language model | 7-day keep, forget |
| Sightings and snapshots in task 308 | A usable cloud language model gets only the matching names and local dates or times. Snapshots wait for [Decision 19, question 1](design.md#decisions). | The cloud gets no local sentence, nearby names or snapshot URLs. Paired pages can get URLs in reply evidence. |
| Face fingerprints, the memory database | No | 7-day keep, forget |
| Teaching close-ups and item fingerprints | No | Kept until the item is forgotten ([Decision 20](design.md#decisions)) |
| Model weights, datasets | Downloaded once | Official sources, checksums |

| Measure | Requirement | Checked by |
|---|---|---|
| One picture per ask, at most 1024 px, metadata removed, never a stream | `ask-one-picture` | Test |
| Only matching records go with a memory question | `ask-memory-context` | Test with a fake provider |
| The cloud vision model has no tools | `ask-question` | Test with a fake provider |
| Cloud switch and working offline | `ask-cloud-switch` | Test |
| API key only from `.env`, never logged; secret scan | `privacy-nothing-in-git` | Secret scan in CI |
| Groq uses `ZEN_CLOUD_API_KEY` and Gemini uses `GEMINI_API_KEY`. The brain checks the environment first, then the git-ignored `.env`. Startup reports whether a cloud key is set. | `privacy-nothing-in-git` | Key-handling tests |
| A face is learned only when the wearer names it | `faces-learn-on-naming` | Test |
| Strangers never named, and nothing stored about them (they may appear in the background of a snapshot, [Decision 19](design.md#decisions), or of a teaching close-up, [Decision 20](design.md#decisions)) | `faces-strangers-unknown` | Test |
| Forget deletes what Decision 22 lists, and says what may remain | `forget-delete-all` | One full test: database, files, live results, model switch and restart |
| 7-day keep | `privacy-no-video-stored` | Test with a fake clock |
| Audio deleted on the laptop, even on failure; faster-whisper when cloud is off | `voice-speech-to-text` | Test |
| `heard` goes only to the wearer. Stream audio and background speech stay in memory. | `privacy-stays-on-laptop` | Fake-worker and clip tests |
| Fixed command list; text is data | `voice-fixed-commands` | Test with 20 hostile phrases |
| HTTPS, pairing, origin check | `security-pairing-code` | Test |
| Upload limits; generated file names; model checksums | `security-upload-checks` | Test |
| Nothing personal in git | `privacy-nothing-in-git` | Hygiene test in CI |

Changes to faces and enrolment, forget, or what is sent to the cloud get a second review by both other teammates before merging ([RULES.md](../RULES.md)).
