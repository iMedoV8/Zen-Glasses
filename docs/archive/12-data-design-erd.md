# 12 — Database design: what we store, and what "forget" deletes

> **In short.** Every table in the memory database, every column and what it means (the **data dictionary**), how tables link (the **ERD**, entity-relationship diagram), where files like snapshots live, how long data is kept, and exactly what "forget" removes.
>
> **Who reads it:** Member 2; anyone checking privacy.

| Field | Value |
|---|---|
| Scope | Runtime memory database (SQLite), file storage, and the training-side data layout |
| Version | 1.0 (draft) |
| Decisions | [Decision 7 (SQLite for memory) SQLite](adr/0007-sqlite-memory.md), [Decision 13 (cloud only on request) cloud on request](adr/0013-hybrid-cloud-on-request.md) |
| Requirements | "Where did I leave it" requirements, "Teach a new item" requirements, "Reminders" requirements, "Faces and people" requirements, "Did I do it today" requirements, "Forget" requirements, "Video search" requirements, "Privacy" requirements |

## 1. Conceptual model

An **entity** is a person or an item the wearer introduced (or a trained item). Entities have **examples** (embeddings), appear in **sightings**, may have **up-close events**, can trigger **reminders**, and people have a **consent record**. Sightings belong to a **capture session** (headset, laptop camera, or uploaded video).

## 2. Entity-relationship diagram

```mermaid
erDiagram
    ENTITY ||--o{ EXAMPLE : "has"
    ENTITY ||--o{ SIGHTING : "is seen in"
    ENTITY ||--o{ UPCLOSE_EVENT : "is held up close in"
    ENTITY ||--o{ REMINDER : "triggers"
    ENTITY ||--o| CONSENT_RECORD : "person has"
    CAPTURE_SESSION ||--o{ SIGHTING : "records"
    CAPTURE_SESSION ||--o{ UPCLOSE_EVENT : "records"
    CAPTURE_SESSION ||--o| VIDEO_JOB : "is produced by"
    SIGHTING |o--o{ REMINDER : "delivered"
    MODEL_ARTIFACT ||--o{ EXAMPLE : "embeds"

    ENTITY {
        int id PK
        string name "unique, case-insensitive"
        string type "person | item"
        string kind "item category, null for people"
        string detector_prompt "null for people"
        string lookalike_group "nullable"
        bool is_trained_item
        datetime created_at
        datetime updated_at
    }
    EXAMPLE {
        int id PK
        int entity_id FK
        string model_name FK "zen-ft | dinov2-frozen | sface"
        blob embedding "float32, L2-normalised"
        int dim
        string crop_path "nullable"
        string source "enrol | training"
        datetime created_at
    }
    CONSENT_RECORD {
        int id PK
        int entity_id FK "unique"
        string given_by "wearer statement"
        string method "voice | typed | paper form"
        datetime given_at
    }
    CAPTURE_SESSION {
        int id PK
        string device "phone-headset | laptop | video"
        string mode "headset | laptop | video"
        datetime started_at
        datetime ended_at "nullable"
    }
    SIGHTING {
        int id PK
        int entity_id FK
        int session_id FK "nullable"
        datetime seen_at
        float confidence
        string bbox_json "[x1,y1,x2,y2] 0-1"
        string snapshot_path
        string nearby_json "names in frame"
        string model_name
        int video_ms "nullable, offset in video"
    }
    UPCLOSE_EVENT {
        int id PK
        int entity_id FK
        int session_id FK "nullable"
        datetime started_at
        datetime logged_at
        float area_share
        float confidence
        string snapshot_path
    }
    REMINDER {
        int id PK
        int trigger_entity_id FK
        string text "1-280 chars"
        string status "pending | delivered | dismissed | cancelled"
        string source "typed | voice | assistant"
        bool repeat
        datetime created_at
        datetime delivered_at "nullable"
        int delivered_sighting_id FK "nullable"
    }
    VIDEO_JOB {
        int id PK
        int session_id FK
        string original_name
        string stored_path
        string status "queued | running | done | failed"
        int frames_processed
        datetime created_at
        datetime finished_at
    }
    MODEL_ARTIFACT {
        string name PK
        string kind "object | face"
        string trained_by "us | pretrained"
        int dim
        float threshold
        string weights_sha256
        string source_run "nullable"
        datetime loaded_at
    }
    COMMAND_LOG {
        int id PK
        string conversation_id
        string tool_name
        string args_json "validated args only"
        string handled_by "cloud_llm | local_llm | fallback | cloud_vision | none"
        bool sent_to_cloud "text or frame went out; content not stored"
        bool confirmed
        int latency_ms
        datetime created_at
    }
    APP_SETTING {
        string key PK
        string value_json
        datetime updated_at
    }
```

`COMMAND_LOG` deliberately stores **no raw transcript** (`privacy-clean-logs`); only the chosen command and its validated arguments. For `ask_about_view` it stores neither the question, the frame nor the answer; `sent_to_cloud` records only that a request went out, so the team can show how often data left the laptop (Decision 13 (cloud only on request)). `MODEL_ARTIFACT` is filled from `artifacts/*/manifest.json` at start-up.

## 3. Data dictionary

All times are stored in UTC (ISO-8601). Booleans are `INTEGER 0/1`. Foreign keys are enforced (`PRAGMA foreign_keys = ON`).

### 3.1 `entity`

| Column | Type | Constraints | Description |
|---|---|---|---|
| id | INTEGER | PK, autoincrement | Identifier |
| name | TEXT | NOT NULL, 1–60 chars, `UNIQUE(lower(name))` | Display name ("Sara's bottle", "Omar") |
| type | TEXT | NOT NULL, CHECK in ('person','item') | Kind of entity |
| kind | TEXT | NULL for people | Item category in words ("water bottle") |
| detector_prompt | TEXT | NULL for people | Prompt sent to YOLO-World (defaults to `kind`) |
| lookalike_group | TEXT | NULL | Group label, e.g. "steel-bottles" |
| is_trained_item | INTEGER | NOT NULL, default 0 | 1 if the item came from training data |
| created_at, updated_at | TEXT | NOT NULL | Timestamps |

Indexes: `UNIQUE(lower(name))`, `INDEX(type)`.

### 3.2 `example`

| Column | Type | Constraints | Description |
|---|---|---|---|
| id | INTEGER | PK | — |
| entity_id | INTEGER | FK → entity.id ON DELETE CASCADE | Owner |
| model_name | TEXT | NOT NULL, FK → model_artifact.name | Model that produced the vector |
| embedding | BLOB | NOT NULL | float32 bytes, L2-normalised |
| dim | INTEGER | NOT NULL | 128 (our head, SFace) or 384 (frozen DINOv2) |
| crop_path | TEXT | NULL | Enrolment crop file, generated name |
| source | TEXT | NOT NULL, CHECK in ('enrol','training') | Origin |
| created_at | TEXT | NOT NULL | — |

Index: `INDEX(entity_id, model_name)`. An item enrolled live gets examples for **both** object models (trained and frozen) so the demo switch works (`mine-model-switch`).

### 3.3 `consent_record`

| Column | Type | Constraints | Description |
|---|---|---|---|
| id | INTEGER | PK | — |
| entity_id | INTEGER | FK → entity.id ON DELETE CASCADE, UNIQUE | Person |
| given_by | TEXT | NOT NULL | "wearer confirmed verbally", "paper form #3" |
| method | TEXT | CHECK in ('voice','typed','paper') | How consent was recorded |
| given_at | TEXT | NOT NULL | — |

A trigger rejects examples with `model_name = 'sface'` for an entity without a consent record (defence in depth for `faces-consent-first`).

### 3.4 `capture_session`

| Column | Type | Constraints | Description |
|---|---|---|---|
| id | INTEGER | PK | — |
| device | TEXT | NOT NULL | "phone-headset", "laptop", "video" |
| mode | TEXT | CHECK in ('headset','laptop','video') | — |
| started_at | TEXT | NOT NULL | — |
| ended_at | TEXT | NULL | Set on disconnect |

### 3.5 `sighting`

| Column | Type | Constraints | Description |
|---|---|---|---|
| id | INTEGER | PK | — |
| entity_id | INTEGER | FK → entity.id ON DELETE CASCADE | What/who |
| session_id | INTEGER | FK → capture_session.id ON DELETE SET NULL | Source |
| seen_at | TEXT | NOT NULL | Frame time |
| confidence | REAL | NOT NULL, 0–1 | Similarity score |
| bbox_json | TEXT | NOT NULL | Normalised box |
| snapshot_path | TEXT | NOT NULL | ≤ 640 px JPEG, generated name |
| nearby_json | TEXT | NOT NULL, default '[]' | Other names in frame |
| model_name | TEXT | NOT NULL | Model that recognised it |
| video_ms | INTEGER | NULL | Offset for video sessions |

Indexes: `INDEX(entity_id, seen_at DESC)`, `INDEX(seen_at)`.

### 3.6 `upclose_event`

| Column | Type | Constraints | Description |
|---|---|---|---|
| id | INTEGER | PK | — |
| entity_id | INTEGER | FK → entity.id ON DELETE CASCADE | Item |
| session_id | INTEGER | FK → capture_session.id ON DELETE SET NULL | — |
| started_at | TEXT | NOT NULL | When area share first passed the threshold |
| logged_at | TEXT | NOT NULL | When 2 s was reached |
| area_share | REAL | NOT NULL | Max box area / frame area |
| confidence | REAL | NOT NULL | Mean match score |
| snapshot_path | TEXT | NOT NULL | Evidence frame |

Index: `INDEX(entity_id, logged_at DESC)`.

### 3.7 `reminder`

| Column | Type | Constraints | Description |
|---|---|---|---|
| id | INTEGER | PK | — |
| trigger_entity_id | INTEGER | FK → entity.id ON DELETE CASCADE | Trigger |
| text | TEXT | NOT NULL, 1–280 chars | Reminder text |
| status | TEXT | NOT NULL, CHECK in ('pending','delivered','dismissed','cancelled'), default 'pending' | Life cycle ([`11`](11-software-design-description.md) §7.1) |
| source | TEXT | CHECK in ('typed','voice','assistant') | Creation path |
| repeat | INTEGER | NOT NULL, default 0 | Repeating reminder |
| created_at | TEXT | NOT NULL | — |
| delivered_at | TEXT | NULL | — |
| delivered_sighting_id | INTEGER | FK → sighting.id ON DELETE SET NULL | Evidence |

Index: `INDEX(status, trigger_entity_id)`.

### 3.8 `video_job`

| Column | Type | Constraints | Description |
|---|---|---|---|
| id | INTEGER | PK | — |
| session_id | INTEGER | FK → capture_session.id ON DELETE CASCADE | Session holding its sightings |
| original_name | TEXT | NOT NULL | Shown only; never used as a path |
| stored_path | TEXT | NOT NULL | Generated name under `data/videos/` |
| status | TEXT | CHECK in ('queued','running','done','failed') | — |
| frames_processed | INTEGER | NOT NULL, default 0 | Progress |
| created_at, finished_at | TEXT | — | — |

### 3.9 `model_artifact`

| Column | Type | Description |
|---|---|---|
| name | TEXT PK | "zen-ft", "dinov2-frozen", "sface" |
| kind | TEXT | 'object' or 'face' |
| trained_by | TEXT | 'us' or 'pretrained' (shown in the audience view, `easy-trained-vs-pretrained`) |
| dim | INTEGER | Embedding size |
| threshold | REAL | Calibrated threshold |
| weights_sha256 | TEXT | Checksum of the loaded file |
| source_run | TEXT | Run directory that produced it |
| loaded_at | TEXT | — |

### 3.10 `command_log` and `app_setting`

`command_log`: one row per handled command (no transcript). `app_setting`: key–value pairs such as `object_model = "trained"`, `retention_days = 7`, `upclose_area_share = 0.15`, `cloud_enabled = true`. The cloud API key is **not** a setting: it lives only in an environment variable (`security-api-key`). Frames sent to the cloud are built in memory and never written to disk.

## 4. Physical schema notes

- `PRAGMA journal_mode = WAL; PRAGMA foreign_keys = ON;`
- Migrations: numbered SQL files in `src/zen_glasses/memory/migrations/`, applied at start-up; version in `PRAGMA user_version`.
- Embedding blobs are loaded into the in-memory `Gallery` at start-up and updated on enrol/forget.

## 5. File storage layout

```text
data/                               # never committed (.gitignore)
  zen.db                            # SQLite memory
  snapshots/YYYY-MM-DD/<uuid>.jpg   # sighting and up-close evidence (≤ 640 px)
  examples/<entity_id>/<uuid>.jpg   # enrolment crops
  videos/<uuid>.mp4                 # uploaded videos (deleted after processing by default)
artifacts/                          # exported models for the brain (never committed)
  zen-ft/{model.safetensors, manifest.json, gallery.npz}
  dinov2-frozen/{manifest.json, gallery.npz}
  sface/{face_recognition_sface_2021dec.onnx, manifest.json}
  yunet/{face_detection_yunet_2023mar.onnx, manifest.json}
datasets/                           # training data (never committed)
  sop/Stanford_Online_Products/…
  zen_lookalikes/raw/<session>/<item_id>/<clip>.mov
  zen_lookalikes/crops/<session>/<item_id>/<frame>.jpg
  headset_clips/<clip_id>.mp4 + labels/<clip_id>.csv
splits/                             # committed: split ID lists (small text files)
  sop_v1/{train.txt,val.txt,test.txt}
  lookalikes_v1/{train.txt,val.txt,test.txt}
runs/<run_name>/                    # never committed: weights, logs, metadata.json
results/                            # committed: summary tables and figures for the report
configs/                            # committed: one YAML per rung and the app config
```

Split ID files contain only image paths or item/session IDs, no personal data, so they are committed for reproducibility (`repeat-fixed-splits`).

## 6. Training-side data model

```mermaid
erDiagram
    DATASET ||--o{ SPLIT : "has"
    SPLIT ||--o{ SAMPLE : "lists"
    LABEL_CLASS ||--o{ SAMPLE : "labels"
    SESSION ||--o{ SAMPLE : "recorded in (ours)"
    LOOKALIKE_GROUP ||--o{ LABEL_CLASS : "groups (ours)"
    RUN }o--|| CONFIG : "uses"
    RUN }o--o{ SPLIT : "reads"
    RUN ||--o{ RESULT : "produces"

    DATASET {
        string name "sop, zen_lookalikes, headset"
        string version
    }
    SPLIT {
        string name "train, val, test, fold-k"
        string file
    }
    SAMPLE {
        string path
        string class_id
        string session_id
    }
    LABEL_CLASS {
        string id
        string category
    }
    SESSION {
        string id "s1 to s4"
        string room
        string lighting
    }
    LOOKALIKE_GROUP {
        string id
        string description
    }
    CONFIG {
        string path
        string rung
    }
    RUN {
        string name
        string commit
        string device
        datetime started
    }
    RESULT {
        string test_set
        string metric
        float value
        float ci_low
        float ci_high
    }
```

## 7. Retention and deletion

| Data | Kept | Deleted by |
|---|---|---|
| Sightings + snapshots | 7 days (setting) | Start-up retention job (`forget-old-sightings`); forget |
| Up-close events | 7 days | Retention job; forget |
| Examples, crops, consent | Until forgotten | Forget (`forget-delete-all`) |
| Reminders | Until deleted or trigger forgotten | Wearer; cascade |
| Audio | Never stored beyond transcription | `finally` block (`voice-delete-audio`) |
| Uploaded videos | Deleted after processing (setting to keep) | Video worker |
| Command log | 7 days | Retention job |

**Forget algorithm** (`forget-delete-all`): in one transaction, collect all file paths of the entity (snapshots of its sightings and up-close events, example crops), delete the entity row (cascades to examples, sightings, up-close events, reminders, consent), commit; then delete the files; then remove the entity from the in-memory galleries and detector prompts. If file deletion fails, the paths are written to a cleanup queue retried at start-up, and the reply says so.

## 8. Data quality rules

| Rule | Where enforced |
|---|---|
| Names 1–60 characters, no control characters | API schema |
| Reminder text 1–280 characters | API schema + DB CHECK |
| Embeddings L2-normalised, correct `dim` for the model | `MemoryStore.add_examples` |
| Faces stored only with consent | Service check + DB trigger |
| No sighting below threshold | `EventRecorder` |
| Splits disjoint by class (SOP) and session (ours) | `data.splits` test |
