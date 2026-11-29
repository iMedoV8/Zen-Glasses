# System: how Zen Glasses is built

> **In short.** How the parts fit together: the phone, the laptop app ("the brain"), the web pages and the cloud. It lists the code folders, the requests and live messages between the brain and the pages, the database tables, the screens, and the privacy measures. The team lead (the brain) and the screens worker (the pages) build to it; the endpoint table and message examples here are the contract between them.
>
> **Who reads it:** the team lead and the screens worker while they build; everyone before touching the brain or the pages.

## 1. The big picture

```mermaid
flowchart LR
    subgraph Phone[iPhone in the VR box]
        hv[Headset page<br/>camera + glass cards]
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
    subgraph Cloud[Cloud provider, only on request]
        cstt[Speech to text]
        cllm[Language model]
        cvlm[Vision model]
    end
    hv -- "pictures, about 4 a second" --> api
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
- The **cloud** is used only when the wearer speaks or asks: command audio goes to cloud speech-to-text, command text to a cloud language model, the records that match a memory question to the language model as context, and for "ask about what I see" one picture (not blurred) to a cloud vision model ([Decision 13 (cloud on request)](design.md#decisions)). The live stream never leaves the laptop.

**Time budget per picture** (estimates): detector about 100 ms, fingerprints about 40 ms, faces about 40 ms, the rest about 20 ms → about 4–5 pictures a second. The phone sends the next picture only after the answer to the previous one (one picture "in flight"), so pictures never pile up. The brain never lets slow work (files, models, the internet) block the live view.

## 2. Code folders

```text
src/zen_glasses/
├── config.py          # settings for the brain (from configs/app.yaml and environment variables)
├── data/              # SOP download, video → crops, blur and duplicate filters, splits, P×K sampler
├── models/            # backbones (ResNet-18, DINOv3, DINOv2), projection head, losses, miners, Embedder
├── train/             # the training runner, Optuna search, augmentation, run records
├── evaluate/          # Recall@K, MAP@R, bootstrap intervals, threshold, result tables
├── export/            # writes model packages to artifacts/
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
app/app.py             # Streamlit lab app (from the prototype), for training only
tests/                 # tests, plus test_repo_hygiene.py
```

**Rules between folders**
- `api` is the only folder that knows about HTTP.
- `perception` never touches the database; `memory` never loads models.
- The training folders (`data`, `train`, `evaluate`, `export`) are never imported by the brain. The brain only loads finished model packages from `artifacts/`.
- `assistant/cloud.py` is the **only** code that talks to the cloud provider.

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


def forget(store: MemoryStore, entity_id: int) -> DeletionReport: ...  # memory/forget.py


class Assistant:  # assistant/service.py
    def handle_text(self, text: str, ctx: ConversationCtx) -> Reply: ...
    def handle_audio(self, audio: bytes, ctx: ConversationCtx) -> Reply: ...  # deletes audio


class AskService:  # assistant/ask.py
    def ask(self, question: str, frame: Frame) -> Reply: ...  # shrinks to 1024 px, strips metadata
```

## 3. How the pages talk to the brain

**Basics**
- Address: `https://<laptop-ip>:8000`, local network only. Data is JSON. Times are UTC. Boxes are `[x1, y1, x2, y2]` scaled 0–1.
- **Pairing:** at start-up the brain prints a 6-digit code. After 5 wrong codes in a row it prints a new one and refuses every code for 60 seconds, so nobody can guess it. Pages that are already paired keep working. A page sends it to `POST /api/pair` and gets a token, sent afterwards as `Authorization: Bearer <token>` (requests) or `?token=` (WebSocket address).
- Only the brain's own pages are accepted (origin check). FastAPI shows interactive docs at `/docs` while developing.
- Errors look like `{"error": {"code": "ENTITY_NOT_FOUND", "message": "No person or item called 'Omer'."}}`. Codes: `VALIDATION_ERROR`, `NOT_PAIRED`, `ENTITY_NOT_FOUND`, `NAME_TAKEN`, `CONFIRMATION_REQUIRED`, `FILE_TOO_LARGE`, `UNSUPPORTED_MEDIA`, `MODEL_NOT_READY`.

### 3.1 Requests (REST)

| Method and path | What it does | Requirement |
|---|---|---|
| `POST /api/pair` | Pairing code → token | `security-pairing-code` |
| `GET /api/health` | Which models are ready; database state | `reliable-demo-twice` |
| `GET /api/entities?type=person\|item` · `GET /api/entities/{id}` | List items and people; one in detail | `screen-memory-page` |
| `PATCH /api/entities/{id}` | Rename, change kind or lookalike group | `screen-memory-page` |
| `DELETE /api/entities/{id}?confirm=true` | Forget; returns the deletion report | `forget-by-name`, `forget-delete-all` |
| `POST /api/enrolments` · `GET /api/enrolments/{id}` | Start teaching an item or person; check progress | `teach-start`, `teach-no-retraining`, `faces-learn-on-naming` |
| `GET /api/entities/{id}/last-seen` | Last sighting with snapshot | `where-last-seen` |
| `GET /api/sightings?entity_id&type&since&until` | Sightings list | `screen-memory-page` |
| `GET /api/people/seen?since` | Who did I see (default: since midnight) | `faces-who-today` |
| `GET /api/did-i?entity_id&since` | Up-close events | `did-i-answer` |
| `GET /api/reminders` · `POST` · `PATCH /{id}` · `DELETE /{id}` | List, create, edit, delete reminders | `remind-on-item`, `remind-on-person` |
| `POST /api/assistant/chat` | A typed command → reply | `voice-push-to-talk`, `voice-fixed-commands` |
| `POST /api/assistant/voice` | Recorded audio (webm/ogg/wav/m4a, ≤ 15 s, ≤ 2 MB) → reply | `voice-speech-to-text` |
| `POST /api/videos` · `GET /api/videos/{id}` · `GET /api/videos/{id}/last-seen?entity_id` | Upload a video, check progress, ask where an item was | `video-last-seen`, `security-upload-checks` |
| `GET /api/snapshots/{date}/{file}` | A snapshot picture | `where-last-seen` |
| `GET /api/settings` · `PUT /api/settings/object-model` | Read settings; switch trained/untrained | `mine-model-switch` |
| `PUT /api/settings/cloud` | Turn cloud use on or off | `ask-cloud-switch` |
| `GET /api/models` | Each model's name, who trained it, where it runs, threshold | `screen-audience-mirror` |
| `GET /api/training/summary` | Ladder results for the audience chart | `screen-audience-mirror` |
| `POST /api/admin/forget-everything` | Delete all memory (two confirmations) | `forget-by-name` |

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

`GET /api/health` reports the detector and both model slots under `models`, with `ready` or `not_loaded`
for each. If one is not loaded, the laptop's terminal says why. `detections` is `real` by default. For page work,
set `detections: fake` in `configs/app.yaml` or run with `ZEN_DETECTIONS=fake`. Then `detections` is `fake` and
the brain sends example detections without running models.

### 3.2 Live messages (WebSocket)

**`/ws/glasses?token=…`** (the headset page). Page → brain:

```json
{ "type": "hello", "device": "phone-headset", "mode": "headset" }
{ "type": "frame", "frame_id": 1042, "ts": 1794048000123, "jpeg_b64": "/9j/4AAQ…" }
{ "type": "tap", "track_id": 7 }
```

Brain → page:

```json
{ "type": "detections", "frame_id": 1042, "latency_ms": 212, "items": [
  { "track_id": 7, "entity_id": 3, "label": "Omar", "type": "person", "confidence": 0.71, "state": "confirmed", "box": [0.41, 0.18, 0.58, 0.47] },
  { "track_id": 9, "entity_id": 12, "label": "Sara's bottle", "type": "item", "confidence": 0.93, "state": "confirmed", "box": [0.62, 0.55, 0.71, 0.88] },
  { "track_id": 10, "entity_id": null, "label": null, "type": "item", "confidence": 0.41, "state": "unsure", "box": [0.20, 0.55, 0.29, 0.88] }
] }
{ "type": "reminder", "reminder_id": 21, "text": "Ask about the deadline", "trigger": { "id": 3, "name": "Omar" }, "speak": true }
{ "type": "enrolment", "id": "en_8f2", "status": "collecting", "message": "Learning Omar: look at them for a few seconds." }
{ "type": "assistant", "reply": "Last seen at 08:12 near the laptop.", "speak": true, "evidence": [{ "snapshot_url": "/api/snapshots/2026-11-23/8c1e.jpg" }] }
{ "type": "cloud", "state": "sending" }
{ "type": "assistant", "reply": "It looks like a digital multimeter.", "speak": true, "source": "cloud_vision", "trained_by": "pretrained" }
{ "type": "cloud", "state": "idle" }
{ "type": "error", "code": "MODEL_NOT_READY", "message": "Models are still loading" }
```

- `cloud` messages drive the "sending to cloud" sign; `state` is `sending`, `idle` or `unavailable`.
- Unknown faces are never sent with a name: at most `{"type": "person", "label": null, "state": "unknown"}`.

**`/ws/audience?token=…`** (the audience page) gets the same messages, plus:

```json
{ "type": "frame_preview", "frame_id": 1042, "jpeg_b64": "…" }
{ "type": "log", "ts": "2026-11-23T10:05:10Z", "line": "Sighting: Sara's bottle (0.93) near laptop" }
{ "type": "metrics", "fps": 4.2, "latency_ms_p50": 230, "object_model": { "name": "zen-ft", "trained_by": "us" } }
```

In real mode, `latency_ms` measures the time from receipt of a picture until its result is ready.
The audience gets `metrics` about once a second while pictures are being processed. FPS counts completed pictures.
The median latency and the model used travel with the same detection and preview update. Fake mode sends no metrics.

### 3.3 The fixed command list

The cloud language model may only pick one of these; its choice is checked on the laptop before anything runs. The simple rules produce the same commands.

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

`ask_about_view` takes the latest picture from the headset stream, shrinks it and removes its metadata, and sends one picture plus the question to the cloud vision model, which gets **no tools**. Its answer is only shown and spoken.

### 3.4 Limits

| What | Limit |
|---|---|
| Pictures from the headset | ≤ 4 per second, one in flight, ≤ 2 MB and ≤ 12 megapixels each |
| Audio | ≤ 15 s, ≤ 2 MB |
| Typed message | ≤ 500 characters |
| Video upload | ≤ 200 MB, ≤ 2 minutes |
| Ask about what I see | ≤ 1 every 3 s; question ≤ 300 characters; picture ≤ 1024 px; answer timeout 8 s |
| Cloud language model | Timeout 5 s, then the simple rules |
| Cloud speech-to-text | Timeout 5 s, then faster-whisper on the laptop |
| Headset connections | 1 (a second one is refused); audience pages ≤ 3 |

Real pictures must be JPEGs. The brain checks their dimensions from the JPEG header before decoding the pixels.
A broken JPEG gets `UNSUPPORTED_MEDIA` and an oversized picture gets `FILE_TOO_LARGE`. A picture received
during processing is dropped with an error.

### 3.5 Hand-overs between the training side and the brain

| What | From → to | Shape |
|---|---|---|
| Model package | `export` → brain | `artifacts/<name>/manifest.json`: name, kind, trained_by, dim, threshold, weights, weights_sha256, source_run, created_at |
| Results summary | `evaluate` → brain, report | `results/ladder_summary.csv` has the columns `rung, test_set, metric, value, ci_low, ci_high, run, ci_low_pictures, ci_high_pictures, trained_by, products, queries` in that order. The first interval draws whole products or items. |
| Split files | `data` → `train`, `evaluate` | `splits/<dataset>_v<k>/<split>.txt`, one picture path per line |
| Run records | `train` → everyone | `runs/<run>/metadata.json`: config, seeds, commit, versions, device, split hashes |

## 4. What the brain stores

All in one SQLite file, `data/zen.db`, on the demo laptop only. Times are UTC.

| Table | Holds | Key columns |
|---|---|---|
| `entity` | Each taught item or enrolled person | name (unique, 1–60 characters), type (person/item), kind, detector prompt, lookalike group |
| `example` | Saved fingerprints for each entity | entity, model name, embedding, crop file. Items get fingerprints for **both** object models, so the switch works |
| `capture_session` | A live session or an uploaded video | device, mode (headset/laptop/video), start, end |
| `sighting` | One sighting | entity, session, time, confidence, box, snapshot file, other names in the picture, model, video offset |
| `upclose_event` | "Held up close" evidence | entity, start, time logged (after 2 s), area share, snapshot file |
| `reminder` | A reminder | trigger entity, text (1–280), status (pending/delivered/dismissed/cancelled), repeat, delivered at |
| `video_job` | An uploaded video's progress | session, stored file (generated name), status, frames done |
| `model_artifact` | Each loaded model | name, kind, trained_by (us/pretrained), threshold, checksum |
| `command_log`, `app_setting` | Handled commands (no transcript); settings such as `object_model`, `retention_days = 7`, `upclose_area_share = 0.15`, `cloud_enabled` | — |

Deleting an entity deletes its examples, sightings, up-close events and reminders with it (database `ON DELETE CASCADE`); `forget` then removes the files. Database changes happen completely or not at all. The cloud API key is never stored in the database.

**Files**

```text
data/                               # never committed
  zen.db                            # the memory
  snapshots/YYYY-MM-DD/<uuid>.jpg   # sighting and up-close evidence (≤ 640 px)
  examples/<entity_id>/<uuid>.jpg   # teaching crops
  videos/<uuid>.mp4                 # uploaded videos (deleted after processing)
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
- **Cards** are drawn in the same place in both eyes. They glide between frames instead of jumping, and hide while the head turns quickly, coming back with the next answer (`screen-cards-steady`).
- **Label card:** above the box, name only (scores are for the audience page). **Not sure:** a small grey card. **Unknown face:** no card.
- **Reminder card:** bottom centre, bell icon, stays 6 s, read aloud. **Reply card:** same place, with a snapshot when there is one. **Cloud answer:** same place, with a cloud icon and "cloud model".
- **Top chips:** "● camera on" (always), connection state, frames per second, and "☁ sending" only while a picture goes to the cloud.
- After 10 minutes: "Time for a break".
- Inside the box the screen cannot be touched directly. **Push to talk** is a tap anywhere (most VR boxes have a button that taps the screen) or a Bluetooth clicker if the box has no button. Say "yes"/"no" to confirm; tapping a box is done on the memory or audience page.
- **Lens correction** (pre-bending the picture against the lens, as the Cardboard SDK does) is added only if the phone streaming quick test shows discomfort without it.

| State | What the wearer sees |
|---|---|
| Set up (before the box) | Eye-spacing slider with two crosses to line up; on iPhone, one tap to allow the motion sensor |
| Connecting | "Connecting to Zen…" |
| Models loading | "Getting ready…" |
| Streaming | Camera + cards |
| Reconnecting | Top chip "Reconnecting…"; cards fade |
| Listening / thinking | Pulsing mic ring / three-dot card |
| Asking the cloud | "☁ sending" chip + three-dot card |
| Cloud unavailable | "I can't reach the cloud right now." Everything else keeps working |
| Error | Plain words: "Lost the laptop. Check Wi-Fi." |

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

A list of items, people and reminders on the left. On the right: the selected thing's last sighting and snapshot, a timeline (filter by day and type), its reminders (edit, delete), video upload, and an ask box with a microphone. Forget opens: "Delete everything about Omar? This can't be undone.", with the counts, and a red **Delete** button.

### 5.4 Look and wording

| Look | Proposal (final values decided in the stills) |
|---|---|
| Card | White at about 18% opacity, 24 px background blur, thin white border |
| Text | White, semibold; headset labels large enough to read in the box |
| Colour | Soft teal for "confirmed"; amber for reminders; grey for "not sure"; never colour alone (icons + text too) |
| Corners and motion | 20–24 px radius; cards fade and scale in over 150 ms; no bouncing |
| Font | The system font (SF Pro on iPhone, Roboto on Android) |

| Situation | Text |
|---|---|
| Where, found / never | "Last seen at 08:12 near the laptop." / "I haven't seen your passport yet." |
| Did I, found / not | "I saw your medicine held up close at 08:14." / "I didn't see your medicine held up close today." |
| Who | "Today you saw Omar at 10:05 and Sara at 13:40." |
| Learned | "Got it: this is Omar." |
| Forget | "Delete everything about Omar? This can't be undone." |
| Not understood | "Sorry, I can: learn something, remind you, find something, tell you who you saw, check if you did something, list reminders, forget, or answer a question about what you see." |
| Cloud off / unreachable / blocked | "Cloud answers are off." / "I can't reach the cloud right now." / "I can't send this view right now." |

Every spoken reply is also shown as text.

## 6. Privacy and safety measures

What leaves the laptop, and what never does:

| Data | Leaves the laptop? | Protection |
|---|---|---|
| Camera pictures | The live stream: no. One picture (not blurred) on an explicit ask | Secure WebSocket, pairing; only event snapshots kept, 7 days |
| Audio | To cloud speech-to-text, only when cloud is on | Deleted on the laptop right after it becomes text; faster-whisper when cloud is off |
| Command text | To the cloud language model, only when cloud is on | The text and the command list; provider terms read first |
| Sightings, snapshots | Only the records that match a memory question, to the cloud language model | 7-day keep, forget |
| Face fingerprints, the memory database | No | 7-day keep, forget |
| Model weights, datasets | Downloaded once | Official sources, checksums |

| Measure | Requirement | Checked by |
|---|---|---|
| One picture per ask, at most 1024 px, metadata removed, never a stream | `ask-one-picture` | Test |
| Only matching records go with a memory question | `ask-memory-context` | Test with a fake provider |
| The cloud vision model has no tools | `ask-question` | Test with a fake provider |
| Cloud switch and working offline | `ask-cloud-switch` | Test |
| API key only from `.env`, never logged; secret scan | `privacy-nothing-in-git` | Secret scan in CI |
| A face is learned only when the wearer names it | `faces-learn-on-naming` | Test |
| Strangers never named, and nothing stored about them (they may appear in the background of a snapshot, [Decision 19](design.md#decisions)) | `faces-strangers-unknown` | Test |
| Forget deletes everything | `forget-delete-all` | Test scanning the database and files |
| 7-day keep | `privacy-no-video-stored` | Test with a fake clock |
| Audio deleted on the laptop, even on failure; faster-whisper when cloud is off | `voice-speech-to-text` | Test |
| Fixed command list; text is data | `voice-fixed-commands` | Test with 20 hostile phrases |
| HTTPS, pairing, origin check | `security-pairing-code` | Test |
| Upload limits; generated file names; model checksums | `security-upload-checks` | Test |
| Nothing personal in git | `privacy-nothing-in-git` | Hygiene test in CI |

Changes to faces and enrolment, forget, or what is sent to the cloud get a second review by both other teammates before merging ([RULES.md](../RULES.md)).
