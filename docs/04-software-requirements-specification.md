# 04 — Software Requirements Specification (SRS)

| Field | Value |
|---|---|
| Standard | ISO/IEC/IEEE 29148:2018, software requirements specification content (tailored) |
| Version | 1.0 (draft) |
| Date | 2026-11-23 |
| Source of truth above this document | [`design.md`](design.md), [`00-project-charter.md`](00-project-charter.md) |
| Non-functional requirements | [`05-non-functional-requirements.md`](05-non-functional-requirements.md) |
| Traceability | [`08-requirements-traceability-matrix.md`](08-requirements-traceability-matrix.md) |

## 1. Introduction

### 1.1 Purpose

This SRS states **what** Zen Glasses must do, in testable statements with stable IDs. Specs (`specs/NNN-*/spec.md`) link to these IDs instead of restating them. Designs and tests trace to them.

### 1.2 Scope

Zen Glasses is a phone-in-VR-box headset and a laptop backend that recognise the wearer's exact items among lookalikes with a model the team trains, remember sightings, enrol new items and consenting people, deliver reminders on sight, answer voice and typed commands, and support a course-grade training and evaluation pipeline. Out of scope: see the charter §5.2.

### 1.3 Definitions

See [`01-glossary.md`](01-glossary.md).

### 1.4 How to read a requirement

| Column | Meaning |
|---|---|
| ID | `FR-AREA-NNN`, never reused or renumbered; a removed requirement is marked *Withdrawn* |
| Requirement | One "shall" statement |
| Priority | MoSCoW: **M**ust, **S**hould, **C**ould, **W**on't (this time) |
| Verify | How it is verified: **T** test (automated), **D** demonstration, **I** inspection, **A** analysis/measurement |
| Source | Where it comes from: design (D), course rubric (C), privacy rules (P), team decision (T) |

## 2. Overall description

### 2.1 Product perspective

```mermaid
flowchart LR
    W[Wearer] -->|looks, speaks, taps| H[Headset view<br/>phone in VR box]
    H <-->|frames, audio / labels, reminders<br/>HTTPS + WebSocket, local Wi-Fi| B[Brain<br/>laptop FastAPI]
    A[Audience view<br/>projector] <-->|mirror, metrics| B
    M[Memory view<br/>laptop browser] <-->|REST| B
    B --- DB[(SQLite memory)]
    B --- MD[Models: our embedding model,<br/>YOLO-World, YuNet+SFace,<br/>faster-whisper, Ollama]
    L[Lab app + training pipeline] -->|weights, galleries, results| B
```

### 2.2 Product functions (summary)

Recognition of the wearer's items (REC) · memory of sightings (MEM) · enrolment (ENR) · reminders (REM) · faces and people (FAC) · voice and typed commands (VOI) · did I do it today (DID) · forget and retention (FGT) · video search (VID) · views (UI) · data pipeline (DATA) · training ladder and evaluation (ML).

### 2.3 User classes

| Class | Description | Main functions |
|---|---|---|
| Wearer | Wears the headset; owns the items | REC, MEM, ENR, REM, DID, VOI |
| Presenter | Runs the demo from the audience view | UI switch, VID |
| Enrolled person | Consenting person recognised by the glasses | FAC (as subject), FGT |
| ML engineer | Team member running data and training pipelines | DATA, ML |

### 2.4 Operating environment

- Brain: one laptop (macOS on Apple Silicon is the reference; Linux/Windows best effort), Python 3.12, local network.
- Headset: a recent Android or iOS phone running Chrome or Safari, inside an openable VR box.
- Audience view: any modern desktop browser on the same network.

### 2.5 Constraints

Local processing only (NFR-PRIV-001); public, documented training data (course); three-person team; course milestone dates.

### 2.6 Assumptions and dependencies

Phone browser grants camera over HTTPS; pretrained models (DINOv2, YOLO-World, YuNet, SFace, faster-whisper, an Ollama model) download once and run offline afterwards; SOP and LFW licences permit course research (to verify).

## 3. Functional requirements

### 3.1 Recognition — "Which one is mine?" (FR-REC)

| ID | Requirement | Pri | Verify | Source |
|---|---|---|---|---|
| FR-REC-001 | The system shall detect candidate objects in each processed frame using the open-vocabulary detector, prompted with the kinds of all enrolled items. | M | T | D |
| FR-REC-002 | The system shall compute an embedding for each detected object crop with the active object model. | M | T | D |
| FR-REC-003 | The system shall label a detection with an item's name only when its similarity to that item's gallery is the best among all items and above the confidence threshold; within a lookalike group at most one detection per frame receives a given item's name. | M | T | D |
| FR-REC-004 | The system shall track detections across frames and show a label only after the same match holds for at least 3 consecutive processed frames. | S | T | T |
| FR-REC-005 | When the best similarity is below the threshold, the system shall show no name (optionally a "not sure" card) and shall not log a sighting. | M | T | P |
| FR-REC-006 | The system shall let the presenter switch at runtime between the trained object model and the frozen pretrained model, using each model's own gallery and threshold. | M | D | D |
| FR-REC-007 | The system shall store each item's lookalike group and use it in evaluation and in the audience view. | S | I | D |

### 3.2 Memory — "Where did I leave it?" (FR-MEM)

| ID | Requirement | Pri | Verify | Source |
|---|---|---|---|---|
| FR-MEM-001 | The system shall log a sighting for each confidently recognised item or enrolled person, at most once every 10 seconds per entity. | M | T | D |
| FR-MEM-002 | Each sighting shall store the time, confidence, normalised box, a snapshot of at most 640 px on the long side, and the names of other entities in the same frame. | M | T | D |
| FR-MEM-003 | Each sighting shall reference the capture session it came from. | S | T | T |
| FR-MEM-004 | Given an entity name, the system shall return its most recent sighting. | M | T | D |
| FR-MEM-005 | Memory answers shall say "last seen" with the time, nearby entities and snapshot, and shall say "I haven't seen it" when no sighting exists; they shall never claim the entity is there now. | M | T | P |
| FR-MEM-006 | The memory view shall list sightings with filters by entity, type and time range. | S | D | D |

### 3.3 Enrolment — "Teach it a new item" (FR-ENR)

| ID | Requirement | Pri | Verify | Source |
|---|---|---|---|---|
| FR-ENR-001 | The wearer shall be able to start enrolment with "this is <name>" spoken, typed, or by tapping a box. | M | T | D |
| FR-ENR-002 | The enrolment target shall be the tapped box; otherwise the largest face (for a person) or the object nearest the centre of view (for an item). | M | T | D |
| FR-ENR-003 | Enrolment shall collect about 10 good crops within 10 seconds, rejecting crops that are too small or too blurred. | M | T | D |
| FR-ENR-004 | An enrolled entity shall be recognisable from the next processed frame, without retraining any model. | M | T | D |
| FR-ENR-005 | A new item kind shall be added to the detector's prompt list. | M | T | D |
| FR-ENR-006 | Enrolling a name that already exists shall ask whether to add examples to it or choose another name. | S | T | T |
| FR-ENR-007 | The wearer shall be able to add examples to an existing entity. | C | T | T |

### 3.4 Reminders (FR-REM)

| ID | Requirement | Pri | Verify | Source |
|---|---|---|---|---|
| FR-REM-001 | The wearer shall be able to create an object reminder (trigger item + text, 1–280 characters) by typing or by voice. | M | T | D |
| FR-REM-002 | The wearer shall be able to create a people reminder with an enrolled person as trigger. | M | T | D |
| FR-REM-003 | A pending reminder shall fire when its trigger is recognised confidently for at least 1 second. | M | T | D |
| FR-REM-004 | A fired reminder shall appear as a glass card in the headset view and be read aloud. | M | D | D |
| FR-REM-005 | A reminder shall fire once and become *delivered*, unless it is marked repeating. | M | T | D |
| FR-REM-006 | Reminders shall have the statuses pending, delivered, dismissed and cancelled, and be listable, editable and deletable. | S | T | D |
| FR-REM-007 | An object reminder shall fire only on its own item, not on a lookalike (consequence of FR-REC-003; measured in trials). | M | A | D |

### 3.5 Faces and people (FR-FAC)

| ID | Requirement | Pri | Verify | Source |
|---|---|---|---|---|
| FR-FAC-001 | The system shall detect faces in each processed frame. | M | T | D |
| FR-FAC-002 | The system shall embed detected faces and name an enrolled person only above the face threshold. | M | T | D |
| FR-FAC-003 | Enrolling a person shall require a consent confirmation ("does <name> agree to be recognised?" → yes), stored as a consent record with the date. | M | T | P |
| FR-FAC-004 | Unknown faces shall be shown as "unknown" at most, and no embedding, snapshot or sighting of an unknown face shall be stored. | M | T | P |
| FR-FAC-005 | "Who did I see today?" shall list enrolled people with sightings since local midnight, with first and last times. | M | T | D |
| FR-FAC-006 | A person's name label shall follow their face across frames. | S | D | D |

### 3.6 Voice and commands (FR-VOI)

| ID | Requirement | Pri | Verify | Source |
|---|---|---|---|---|
| FR-VOI-001 | The headset and memory views shall offer push-to-talk that records up to 15 seconds of audio and sends it to the brain. | M | D | D |
| FR-VOI-002 | The brain shall transcribe audio locally with faster-whisper. | M | T | D |
| FR-VOI-003 | The brain shall map a transcript or typed message to exactly one command from the fixed set (FR-VOI-009) using the local language model with tool calling. | M | T | D |
| FR-VOI-004 | When the language model is unavailable, times out (> 5 s) or returns an invalid call, the fixed-command fallback parser shall handle the message. | M | T | D |
| FR-VOI-005 | Every command shall be available by typing. | M | T | D |
| FR-VOI-006 | Replies shall be shown as text and read aloud by the browser. | M | D | D |
| FR-VOI-007 | Commands that delete data shall require an explicit confirmation before acting. | M | T | P |
| FR-VOI-008 | Audio shall be deleted immediately after transcription, also when transcription fails. | M | T | P |
| FR-VOI-009 | The command set shall be: name this, add reminder, where last seen, who did I see, did I, list reminders, forget. Text from speech or the model shall never act outside this set. | M | T | P |

### 3.7 Did I do it today? (FR-DID)

| ID | Requirement | Pri | Verify | Source |
|---|---|---|---|---|
| FR-DID-001 | The system shall log an up-close event when a named item's box covers at least the configured share of the frame (default 15%) continuously for at least 2 seconds. | S | T | D |
| FR-DID-002 | "Did I … <item> today?" shall be answered from today's up-close events. | S | T | D |
| FR-DID-003 | The answer shall say the item was "seen held up close at <time>" with the snapshot, and shall never state that the action was done. | S | T | P |
| FR-DID-004 | A glance shorter than 2 seconds shall not create an event. | S | T | D |

### 3.8 Forget and retention (FR-FGT)

| ID | Requirement | Pri | Verify | Source |
|---|---|---|---|---|
| FR-FGT-001 | The wearer shall be able to forget an entity by name (voice, typing or memory view), after confirmation. | M | T | P |
| FR-FGT-002 | Forgetting shall delete, in one transaction, the entity, its examples, sightings, up-close events, reminders and consent record, and then their files. | M | T | P |
| FR-FGT-003 | A forgotten entity shall disappear from the live view from the next processed frame. | M | T | P |
| FR-FGT-004 | Forgetting shall report the number of records and files deleted. | S | T | T |
| FR-FGT-005 | At start-up, sightings and snapshots older than the retention period (default 7 days) shall be deleted. | S | T | P |
| FR-FGT-006 | A "forget everything" reset shall delete all memory data after a double confirmation. | C | T | P |

### 3.9 Video search (FR-VID)

| ID | Requirement | Pri | Verify | Source |
|---|---|---|---|---|
| FR-VID-001 | The presenter shall be able to upload a recorded video (MP4/MOV, ≤ 2 minutes). | S | D | D |
| FR-VID-002 | The brain shall process the video at a configurable sample rate (default 4 frames per second) into sightings of a "video" capture session. | S | T | D |
| FR-VID-003 | For an item, the system shall answer with the timestamp and frame of its last confident appearance in the video. | S | T | D |

### 3.10 Views (FR-UI)

| ID | Requirement | Pri | Verify | Source |
|---|---|---|---|---|
| FR-UI-001 | The headset view shall show the rear camera feed twice, side by side, sized for a VR box. | M | D | D |
| FR-UI-002 | The headset view shall send frames to the brain over a WebSocket at up to 4 per second, with one frame in flight at a time. | M | T | D |
| FR-UI-003 | The headset view shall draw glass cards anchored to labelled boxes in both eye views. | M | D | D |
| FR-UI-004 | The headset view shall show fired reminders and assistant replies as cards. | M | D | D |
| FR-UI-005 | The headset and memory views shall offer push-to-talk and a text box. | M | D | D |
| FR-UI-006 | The audience view shall mirror the wearer's view and show confidence scores, a live log and FPS/latency metrics. | M | D | D |
| FR-UI-007 | The audience view shall offer the trained/untrained model switch. | M | D | D |
| FR-UI-008 | The memory view shall list entities, sightings and reminders, with forget and edit actions. | S | D | D |
| FR-UI-009 | Every view that uses the camera shall show a visible "camera on" indicator. | M | I | P |
| FR-UI-010 | Views shall show connection status and reconnect automatically; the laptop webcam can replace the phone as camera. | S | D | T |
| FR-UI-011 | The headset view shall keep the screen awake while streaming. | S | D | T |

### 3.11 Data acquisition and preprocessing (FR-DATA)

| ID | Requirement | Pri | Verify | Source |
|---|---|---|---|---|
| FR-DATA-001 | The pipeline shall download SOP, verify the file checksums, use the official class-disjoint train/test split and hold out a validation subset of training classes. | M | T | C |
| FR-DATA-002 | Zen Lookalikes shall be recorded following the protocol in [`16-data-management-plan.md`](16-data-management-plan.md) (groups, sessions, clips, no people). | M | I | C |
| FR-DATA-003 | The pipeline shall turn videos into frames and object crops with the detector, labelled from their folder. | M | T | C |
| FR-DATA-004 | Crops below a blur threshold (Laplacian variance) shall be removed. | M | T | C |
| FR-DATA-005 | Near-duplicate crops shall be removed with perceptual hashing. | M | T | C |
| FR-DATA-006 | Our data shall be split by recording session; a test shall fail if any class (SOP) or session (ours) appears in two splits. | M | T | C |
| FR-DATA-007 | The pipeline shall produce a preprocessing report: counts per class/split, removals per filter, sample grids. | M | I | C |
| FR-DATA-008 | Headset clips shall be labelled with the items visible per time range for evaluation. | S | I | C |
| FR-DATA-009 | Zen Lookalikes shall be released with a datasheet after the team lead's approval. | S | I | C |
| FR-DATA-010 | A fake-data generator shall produce a small dataset with the same layout, for the smoke test. | M | T | T |

### 3.12 Training ladder and evaluation (FR-ML)

| ID | Requirement | Pri | Verify | Source |
|---|---|---|---|---|
| FR-ML-001 | Rung 0: train a ResNet-18 from random initialisation with triplet loss. | M | T | C |
| FR-ML-002 | Rung 1: frozen DINOv2-small features with nearest-neighbour retrieval. | M | T | C |
| FR-ML-003 | Rung 2: frozen features with a logistic-regression probe. | M | T | C |
| FR-ML-004 | Rung 3: fine-tune the last 2 transformer blocks and a projection head with triplet loss and random triplets. | M | T | C |
| FR-ML-005 | Rung 4: add batch-hard negative mining to rung 3. | M | T | C |
| FR-ML-006 | Rung 5: compare contrastive, triplet, multi-similarity, ArcFace and SupCon losses under the same budget. | M | T | C |
| FR-ML-007 | Rung 6: compare last-2-blocks, full and LoRA fine-tuning, each with and without layer-wise learning-rate decay. | M | T | C |
| FR-ML-008 | Rung 7: add head-camera augmentation (motion blur, low light, tilt, crop jitter). | M | T | C |
| FR-ML-009 | Rung 8: fine-tune the best SOP model on Zen Lookalikes training sessions (stage 2). | M | T | C |
| FR-ML-010 | Hyperparameters shall be searched with Optuna on validation folds only. | M | T | C |
| FR-ML-011 | An evaluation command shall compute Recall@1, Recall@5 and MAP@R with 95% CIs for every rung on all three test sets and write them to `results/`. | M | T | C |
| FR-ML-012 | The pipeline shall produce the "watch it learn" embedding animation for a chosen run. | S | D | D |
| FR-ML-013 | The confidence threshold of each runtime model shall be calibrated on validation data. | M | T | D |
| FR-ML-014 | The pipeline shall export the chosen model, its threshold and galleries for the brain. | M | T | D |
| FR-ML-015 | Few-shot enrolment shall be evaluated on held-out items (ours vs pretrained). | S | T | C |

## 4. External interface requirements

| Interface | Requirement summary | Detail |
|---|---|---|
| User interfaces | Headset, audience, memory views; lab app | [`14-ui-ux-specification.md`](14-ui-ux-specification.md) |
| Software interfaces | REST + WebSocket API; Ollama HTTP API; model files | [`13-api-specification.md`](13-api-specification.md) |
| Hardware interfaces | Phone rear camera and microphone via browser; laptop webcam | [`09-architecture.md`](09-architecture.md) |
| Communications | HTTPS and WSS on the local network only | NFR-SEC-001 |

## 5. Data requirements

Entities, attributes and retention are specified in [`12-data-design-erd.md`](12-data-design-erd.md). Datasets in [`16-data-management-plan.md`](16-data-management-plan.md).

## 6. Requirement counts

| Area | Must | Should | Could | Total |
|---|---|---|---|---|
| REC | 5 | 2 | 0 | 7 |
| MEM | 4 | 2 | 0 | 6 |
| ENR | 5 | 1 | 1 | 7 |
| REM | 6 | 1 | 0 | 7 |
| FAC | 5 | 1 | 0 | 6 |
| VOI | 9 | 0 | 0 | 9 |
| DID | 0 | 4 | 0 | 4 |
| FGT | 3 | 2 | 1 | 6 |
| VID | 0 | 3 | 0 | 3 |
| UI | 8 | 3 | 0 | 11 |
| DATA | 8 | 2 | 0 | 10 |
| ML | 13 | 2 | 0 | 15 |
| **Total** | **66** | **23** | **2** | **91** |

## 7. Won't have (this time)

Hand tracking and the "packed into bag" event; training our own face, speech or language models; cloud processing; multi-user accounts; native mobile apps.
