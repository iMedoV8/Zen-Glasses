# 04 — Requirements: what Zen Glasses must do

> **In short.** This is the list of everything the glasses must do, one line per requirement. Each requirement has a short **tag** (for example `ask-blur-faces`) so specs, code and tests can point to it. If you only want the big picture, read the [plan summary](plan-summary.md) instead.
>
> **Who reads it:** everyone before starting a task; the person writing a spec copies the tags it covers.

| Field | Value |
|---|---|
| Based on | ISO/IEC/IEEE 29148 (the usual standard for a requirements document), simplified for a 3-person course project |
| Version | 1.1 (draft, plain-language rewrite 2026-11-24) |
| Above this document | [`design.md`](../design.md) (the approved design) and the [project charter](00-project-charter.md) |
| Quality requirements (speed, privacy, security…) | [`05-non-functional-requirements.md`](05-non-functional-requirements.md) |
| Requirement → design → test table | [`08-requirements-traceability-matrix.md`](08-requirements-traceability-matrix.md) |

## 1. How to read this document

Each row is one requirement:

| Column | Meaning |
|---|---|
| **Tag** | A short, readable name, like `ask-blur-faces`. The first word is the feature (`ask`, `mine`, `remind`…). Tags are never reused; a removed requirement stays in the table marked *Withdrawn*. |
| **What it must do** | One plain sentence. Numbers in it are exact. |
| **Priority** | **Must** (the project fails without it), **Should** (important, cut only if we are late), **Could** (nice to have). |
| **Checked by** | **Automated test** (code checks it), **Live demo** (we show it working), **Review** (a person reads the code or document), **Measurement** (we time or count it in trials). |
| **Why we need it** | **Design** (the approved design), **Course grading** (the rubric), **Privacy rules** (`RULES.md` §3), **Team decision**. |

### Words used here

| Word | Meaning |
|---|---|
| Item / person | Something the wearer taught the glasses: an object (bottle, keys) or a person who agreed to be recognised |
| Lookalike group | A set of near-identical items (four identical bottles). Only the right one should get the label |
| Embedding ("fingerprint") | A list of numbers a model makes from a picture. Pictures of the same thing get similar fingerprints, so we can compare them |
| Confidence threshold | The minimum match score needed before the glasses show a name. Below it they say "not sure" |
| Sighting | A saved record that something was seen: when, how sure, and a small snapshot |
| Teach / enrol | Show the glasses something new so they can recognise it later |
| Frozen / pretrained model | A model trained by someone else and used as-is. "Trained by us" means we changed its weights with our own training |
| Rung | One step of the training ladder (rungs 0–8). Each adds one technique |
| Language model | An AI that understands text; here it picks which command the wearer meant |
| Fixed-phrase parser | Simple rules that understand the known command phrases; the backup when language models fail |
| Cloud | A company's servers on the internet. Used only on request (Decision 13) |
| Validation / test data | Validation data is used to tune settings; test data is used once, for the final number |
| Recall@1, Recall@5, MAP@R | Scores for "did the right item come first / in the top 5"; MAP@R also rewards ranking all correct matches high |
| 95% confidence interval | The range the true score is very likely in; it shows how much a number could move by chance |

Everything else is in the [glossary](01-glossary.md).

## 2. The big picture

### 2.1 How the parts fit

```mermaid
flowchart LR
    W[Wearer] -->|looks, speaks, taps| H[Headset page<br/>phone in VR box]
    H <-->|frames, audio / labels, reminders<br/>local Wi-Fi| B[Laptop app<br/>the brain]
    A[Audience page<br/>projector] <-->|mirror, scores| B
    M[Memory page<br/>laptop browser] <-->|lists, forget| B
    B --- DB[(Memory database)]
    B --- MD[Models: our trained model,<br/>object detector, face models,<br/>speech to text, local language model]
    B -.->|only when asked: command text,<br/>one face-blurred frame| CL[Cloud language and<br/>vision models]
    L[Training pipeline] -->|trained model, results| B
```

### 2.2 Who uses it

| Person | What they do | Main features |
|---|---|---|
| Wearer | Wears the headset; owns the items | Which one is mine, where did I leave it, teach, reminders, did I, voice, ask |
| Presenter | Runs the demo from the audience page | Model switch, video search |
| Enrolled person | Someone who agreed to be recognised | Faces (as the person recognised), forget |
| ML engineer | Team member running data and training | Data, training ladder |

### 2.3 Where it runs

- **Laptop app:** one laptop (a Mac with Apple Silicon is our reference; Linux and Windows best effort), Python 3.12, on the local network.
- **Headset:** a recent Android or iPhone running Chrome or Safari, inside an openable VR box.
- **Audience page:** any modern browser on the same network.

### 2.4 Limits we work within

- The live view runs on the laptop; cloud models are used only on request (`privacy-stays-on-laptop`).
- Training data must be public and documented (course rule).
- Three students and fixed course deadlines.

### 2.5 What we assume

- The phone browser lets a page use the camera over HTTPS on the local network.
- Pretrained models download once and then work without internet.
- The cloud features (all "Ask about what I see" requirements and the cloud part of `voice-understand-command`) need internet, an API key and a spending limit; without them the glasses use the local paths.
- The SOP and LFW licences allow course research (to check).

## 3. Requirements by feature

### 3.1 Which one is mine

Among near-identical lookalikes, only the wearer's own item gets a label. This is the part our trained model does.

| Tag | What it must do | Priority | Checked by | Why we need it |
|---|---|---|---|---|
| `mine-find-objects` | In every processed frame, the object detector finds things of the kinds the wearer has taught (for example "bottle", "keys"). | Must | Automated test | Design |
| `mine-fingerprint-objects` | Each object found is turned into an embedding (a list of numbers that works like a fingerprint) by the active object model. | Must | Automated test | Design |
| `mine-name-only-if-sure` | An object gets an item's name only when it matches that item better than any other item **and** the match is above the confidence threshold. Within one lookalike group, only one object per frame can get a given name. | Must | Automated test | Design |
| `mine-steady-labels` | A name appears only after the same match holds for at least 3 frames in a row, so labels don't flicker. | Should | Automated test | Team decision |
| `mine-not-sure` | When the best match is below the threshold, no name is shown (at most a grey "not sure" card) and no sighting is logged. | Must | Automated test | Privacy rules |
| `mine-model-switch` | The presenter can switch, while running, between our trained model and the untrained (frozen) pretrained model; each uses its own saved examples and threshold. | Must | Live demo | Design |
| `mine-lookalike-groups` | Each item remembers which lookalike group it belongs to; this is used in testing and on the audience screen. | Should | Review | Design |

### 3.2 Where did I leave it

The glasses remember when and where they last saw something, so they can answer "where are my keys?".

| Tag | What it must do | Priority | Checked by | Why we need it |
|---|---|---|---|---|
| `where-log-sightings` | Every confidently recognised item or enrolled person is logged as a sighting, at most once every 10 seconds per thing. | Must | Automated test | Design |
| `where-sighting-details` | A sighting stores the time, the confidence, where in the frame it was, a small snapshot (640 px at most) and the names of other things seen in the same frame. | Must | Automated test | Design |
| `where-session-link` | Each sighting records which recording session it came from (live, or an uploaded video). | Should | Automated test | Team decision |
| `where-last-seen` | Given a name, the glasses find its most recent sighting. | Must | Automated test | Design |
| `where-honest-wording` | Answers say "last seen" with the time, what was nearby and the snapshot, or "I haven't seen it". They never claim the thing is there now. | Must | Automated test | Privacy rules |
| `where-sightings-list` | The memory page lists sightings and can filter them by name, type and time. | Should | Live demo | Design |

### 3.3 Teach a new item

The wearer can teach the glasses a new item or person from about 10 pictures, without retraining.

| Tag | What it must do | Priority | Checked by | Why we need it |
|---|---|---|---|---|
| `teach-start` | The wearer starts teaching by saying or typing "this is <name>", or by tapping a box. | Must | Automated test | Design |
| `teach-pick-target` | What gets learned: the tapped box; otherwise the largest face (for a person) or the object nearest the centre (for an item). | Must | Automated test | Design |
| `teach-collect-pictures` | Teaching collects about 10 good pictures within 10 seconds and skips pictures that are too small or blurry. | Must | Automated test | Design |
| `teach-no-retraining` | A newly taught thing is recognised from the very next frame, without retraining any model. | Must | Automated test | Design |
| `teach-new-kind` | A new kind of thing (for example "charger") is added to the detector's list of words to look for. | Must | Automated test | Design |
| `teach-name-clash` | If the name already exists, the glasses ask whether to add pictures to it or pick another name. | Should | Automated test | Team decision |
| `teach-add-pictures` | The wearer can add more pictures to something already taught. | Could | Automated test | Team decision |

### 3.4 Reminders

A note pops up and is read aloud when the glasses see a chosen item or person.

| Tag | What it must do | Priority | Checked by | Why we need it |
|---|---|---|---|---|
| `remind-on-item` | The wearer can create an item reminder (which item + a note of 1–280 characters) by typing or by voice. | Must | Automated test | Design |
| `remind-on-person` | The wearer can create a person reminder that fires when an enrolled person is seen. | Must | Automated test | Design |
| `remind-fire` | A waiting reminder fires when its item or person is recognised confidently for at least 1 second. | Must | Automated test | Design |
| `remind-show-and-say` | A fired reminder appears as a glass card on the headset and is read aloud. | Must | Live demo | Design |
| `remind-once` | A reminder fires once and is then marked delivered, unless it was set to repeat. | Must | Automated test | Design |
| `remind-manage` | Reminders are waiting, delivered, dismissed or cancelled, and can be listed, edited and deleted. | Should | Automated test | Design |
| `remind-right-lookalike` | An item reminder fires only on its own item, never on a lookalike (follows from `mine-name-only-if-sure`; measured in trials). | Must | Measurement | Design |

### 3.5 Faces and people

The glasses can learn the faces of people who agree, and answer "who did I see today?". Strangers are never named or stored.

| Tag | What it must do | Priority | Checked by | Why we need it |
|---|---|---|---|---|
| `faces-detect` | In every processed frame, faces are found. | Must | Automated test | Design |
| `faces-name-if-sure` | A face gets an enrolled person's name only above the face confidence threshold. | Must | Automated test | Design |
| `faces-consent-first` | Learning a person's face needs their consent first ("Does <name> agree to be recognised?" → yes). The consent is saved with the date. | Must | Automated test | Privacy rules |
| `faces-strangers-unknown` | Unknown faces are shown as "unknown" at most. Nothing about them (fingerprint, snapshot or sighting) is ever stored. | Must | Automated test | Privacy rules |
| `faces-who-today` | "Who did I see today?" lists the enrolled people seen since midnight, with the first and last time. | Must | Automated test | Design |
| `faces-label-follows` | A person's name label follows their face as they move. | Should | Live demo | Design |

### 3.6 Voice and commands

Everything can be done by voice or by typing. Speech becomes text on the laptop; a language model picks the command.

| Tag | What it must do | Priority | Checked by | Why we need it |
|---|---|---|---|---|
| `voice-push-to-talk` | The headset and memory pages have a push-to-talk button that records up to 15 seconds and sends it to the laptop. | Must | Live demo | Design |
| `voice-speech-to-text-local` | Speech is turned into text on the laptop with faster-whisper. | Must | Automated test | Design |
| `voice-understand-command` | The text (spoken or typed) is matched to exactly one command from the fixed list (`voice-fixed-commands`). A cloud language model does this first; the local Ollama model does it when the cloud is off or fails (Decision 13). | Must | Automated test | Design |
| `voice-fallback-parser` | When no language model gives a valid answer (it is off, takes longer than 5 seconds, or answers wrongly), a simple fixed-phrase parser handles the message. | Must | Automated test | Design |
| `voice-typing-works` | Every command can also be typed. | Must | Automated test | Design |
| `voice-show-and-say` | Replies are shown as text and read aloud. | Must | Live demo | Design |
| `voice-confirm-deletes` | Commands that delete data ask for a clear "yes" first. | Must | Automated test | Privacy rules |
| `voice-delete-audio` | Audio is deleted right after it becomes text, even when that fails. | Must | Automated test | Privacy rules |
| `voice-fixed-commands` | The only commands are: name this, add reminder, where last seen, who did I see, did I, list reminders, forget, ask about what I see. Text from speech or from a model can never do anything outside this list. | Must | Automated test | Privacy rules |
| `voice-cloud-text-only` | Only the command text (never audio) and the list of commands go to the cloud language model, and its answer is checked on the laptop before anything runs. | Must | Automated test | Privacy rules |

### 3.7 Did I do it today

"Did I take my medicine?" is answered from whether the item was held up close today.

| Tag | What it must do | Priority | Checked by | Why we need it |
|---|---|---|---|---|
| `did-i-log-up-close` | An "up close" event is logged when a named item fills at least 15% of the frame (adjustable) for at least 2 seconds without a break. | Should | Automated test | Design |
| `did-i-answer` | "Did I … <item> today?" is answered from today's up-close events. | Should | Automated test | Design |
| `did-i-honest-wording` | The answer says the item was "seen held up close at <time>", with the snapshot. It never says the action was done. | Should | Automated test | Privacy rules |
| `did-i-ignore-glances` | A glance shorter than 2 seconds does not count. | Should | Automated test | Design |

### 3.8 Forget

"Forget Omar" deletes every trace of a person or item. Old sightings are deleted after 7 days.

| Tag | What it must do | Priority | Checked by | Why we need it |
|---|---|---|---|---|
| `forget-by-name` | The wearer can forget a person or item by name (voice, typing or the memory page), after confirming. | Must | Automated test | Privacy rules |
| `forget-delete-all` | Forgetting deletes, in one step that either fully happens or not at all, the person or item, their pictures, sightings, up-close events, reminders and consent record, and then their files. | Must | Automated test | Privacy rules |
| `forget-gone-from-view` | Something forgotten disappears from the live view from the next frame. | Must | Automated test | Privacy rules |
| `forget-report` | Forgetting reports how many records and files were deleted. | Should | Automated test | Team decision |
| `forget-old-sightings` | When the laptop app starts, sightings and snapshots older than the keep period (7 days by default) are deleted. | Should | Automated test | Privacy rules |
| `forget-everything` | A "forget everything" reset deletes all memory after the wearer confirms twice. | Could | Automated test | Privacy rules |

### 3.9 Video search

The presenter can upload a walk-through video and ask where something appeared in it.

| Tag | What it must do | Priority | Checked by | Why we need it |
|---|---|---|---|---|
| `video-upload` | The presenter can upload a recorded video (MP4 or MOV, 2 minutes at most). | Should | Live demo | Design |
| `video-process` | The laptop goes through the video (4 frames per second by default, adjustable) and logs sightings as a "video" session. | Should | Automated test | Design |
| `video-last-seen` | For an item, the glasses answer with the time and frame of its last confident appearance in the video. | Should | Automated test | Design |

### 3.10 Screens

The three pages: headset (phone in the VR box), audience (projector) and memory (laptop).

| Tag | What it must do | Priority | Checked by | Why we need it |
|---|---|---|---|---|
| `screen-stereo-view` | The headset page shows the rear camera twice, side by side, sized for a VR box. | Must | Live demo | Design |
| `screen-send-frames` | The headset page sends up to 4 frames per second to the laptop and waits for each answer before sending the next. | Must | Automated test | Design |
| `screen-glass-cards` | The headset page draws glass cards on labelled things, in both eye views. | Must | Live demo | Design |
| `screen-reply-cards` | The headset page shows fired reminders and assistant replies as cards. | Must | Live demo | Design |
| `screen-talk-and-type` | The headset and memory pages have push-to-talk and a text box. | Must | Live demo | Design |
| `screen-audience-mirror` | The audience page mirrors the wearer's view and shows confidence scores, a live log, frames per second and delay. | Must | Live demo | Design |
| `screen-model-switch-button` | The audience page has the trained/untrained model switch. | Must | Live demo | Design |
| `screen-memory-page` | The memory page lists people, items, sightings and reminders, with forget and edit buttons. | Should | Live demo | Design |
| `screen-camera-on` | Every page that uses the camera shows a visible "camera on" sign. | Must | Review | Privacy rules |
| `screen-reconnect` | Pages show whether they are connected and reconnect by themselves; the laptop webcam can replace the phone camera. | Should | Live demo | Team decision |
| `screen-stay-awake` | The headset page keeps the phone screen on while streaming. | Should | Live demo | Team decision |

### 3.11 Data

Getting and cleaning the datasets. This is graded (20%).

| Tag | What it must do | Priority | Checked by | Why we need it |
|---|---|---|---|---|
| `data-sop-download` | The pipeline downloads Stanford Online Products (SOP), checks the files, uses its official train/test split (no product is in both) and keeps some training products aside for validation. | Must | Automated test | Course grading |
| `data-record-lookalikes` | Zen Lookalikes is recorded following the recording rules in the data plan (groups, sessions, clips, no people). | Must | Review | Course grading |
| `data-crop-objects` | The pipeline turns videos into frames, and frames into object crops with the detector, labelled by their folder. | Must | Automated test | Course grading |
| `data-drop-blurry` | Crops that are too blurry (measured by a sharpness score) are removed. | Must | Automated test | Course grading |
| `data-drop-duplicates` | Crops that are almost the same picture are removed (using a picture fingerprint called a perceptual hash). | Must | Automated test | Course grading |
| `data-no-leaks` | Our data is split by recording session. A test fails if any SOP product or any of our sessions appears in two splits. | Must | Automated test | Course grading |
| `data-report` | The pipeline writes a preprocessing report: counts per product and split, how many crops each filter removed, and sample pictures. | Must | Review | Course grading |
| `data-label-headset-clips` | Headset clips are labelled with which items are visible at which times, for testing. | Should | Review | Course grading |
| `data-release` | Zen Lookalikes is released publicly with a datasheet, after the team lead approves. | Should | Review | Course grading |
| `data-fake-set` | A fake-data generator makes a small dataset with the same layout, for the quick end-to-end test. | Must | Automated test | Team decision |

### 3.12 Training ladder

The training ladder: each rung adds one training technique and measures what it adds. This is the most graded part (40%).

| Tag | What it must do | Priority | Checked by | Why we need it |
|---|---|---|---|---|
| `train-rung0-from-scratch` | Rung 0: train a ResNet-18 from scratch (random start) with triplet loss. | Must | Automated test | Course grading |
| `train-rung1-frozen` | Rung 1: frozen DINOv2-small features with nearest-neighbour search. | Must | Automated test | Course grading |
| `train-rung2-probe` | Rung 2: frozen features with a simple logistic-regression classifier on top. | Must | Automated test | Course grading |
| `train-rung3-fine-tune` | Rung 3: fine-tune the last 2 blocks of DINOv2 plus a small output layer, with triplet loss and random triplets. | Must | Automated test | Course grading |
| `train-rung4-hard-negatives` | Rung 4: rung 3 plus batch-hard mining (train on the hardest lookalikes in each batch). | Must | Automated test | Course grading |
| `train-rung5-losses` | Rung 5: compare five losses (contrastive, triplet, multi-similarity, ArcFace, SupCon) with the same training budget. | Must | Automated test | Course grading |
| `train-rung6-styles` | Rung 6: compare fine-tuning the last 2 blocks, the whole model, and LoRA, each with and without layer-wise learning-rate decay. | Must | Automated test | Course grading |
| `train-rung7-head-camera` | Rung 7: add head-camera augmentation (motion blur, low light, tilt, shifted crops). | Must | Automated test | Course grading |
| `train-rung8-own-data` | Rung 8: fine-tune the best SOP model further on our Zen Lookalikes training sessions (stage 2). | Must | Automated test | Course grading |
| `train-tune-on-validation` | Settings (hyperparameters) are searched with Optuna using validation data only. | Must | Automated test | Course grading |
| `train-evaluate` | One evaluation command computes Recall@1, Recall@5 and MAP@R with 95% confidence intervals for every rung on all three test sets, and saves them in `results/`. | Must | Automated test | Course grading |
| `train-learning-animation` | The pipeline makes the "watch it learn" animation for a chosen run. | Should | Live demo | Design |
| `train-threshold` | Each live model's confidence threshold is set on validation data. | Must | Automated test | Design |
| `train-export` | The pipeline exports the chosen model, its threshold and its saved examples for the laptop app. | Must | Automated test | Design |
| `train-few-shot-test` | Learning from a few pictures is tested on items the model never saw (ours vs pretrained). | Should | Automated test | Course grading |

### 3.13 Ask about what I see

The wearer asks a question about what they see; one frame, with faces blurred, goes to a cloud model, which answers. Cloud is used only when asked (Decision 13).

| Tag | What it must do | Priority | Checked by | Why we need it |
|---|---|---|---|---|
| `ask-question` | The wearer can ask a question about the current view by voice or typing ("what is this?", "read this", "translate this"); a cloud vision model answers. | Should | Live demo | Team decision |
| `ask-blur-faces` | Before a frame leaves the laptop, every detected face is blurred (with a margin), the frame is shrunk to 1024 px at most, and hidden metadata is removed. | Must | Automated test | Privacy rules |
| `ask-no-send-if-unsure` | If face detection fails or is not ready, the frame is not sent, and the wearer is told why. | Must | Automated test | Privacy rules |
| `ask-one-frame` | One frame per question, at most one question every 3 seconds (adjustable). Frames are never sent continuously. | Must | Automated test | Privacy rules |
| `ask-no-tools` | The cloud vision model cannot run any command. Its answer is only shown and spoken, and it cannot create, change or delete anything. | Must | Automated test | Privacy rules |
| `ask-label-answer` | The answer is shown as a card, read aloud, and labelled "cloud model (pretrained)". | Should | Live demo | Course grading |
| `ask-offline-ok` | If the cloud is off, unreachable, has no key, or takes longer than 8 seconds, the glasses say so plainly and everything local keeps working. | Must | Automated test | Team decision |
| `ask-sending-sign` | The headset and audience pages show a "sending to cloud" sign while a frame is being sent. | Should | Live demo | Privacy rules |
| `ask-cloud-switch` | One setting (`cloud_enabled`) turns all cloud use off. With it off, every other command works through the local paths. | Must | Automated test | Privacy rules |

## 4. Connections to other systems

| Connection | Summary | Details |
|---|---|---|
| Pages people use | Headset, audience and memory pages; lab app | [`14-ui-ux-specification.md`](14-ui-ux-specification.md) |
| Software | The laptop app's web API; the local Ollama model; the cloud provider's API (Decision 13); model files | [`13-api-specification.md`](13-api-specification.md) |
| Hardware | Phone camera and microphone through the browser; laptop webcam | [`09-architecture.md`](09-architecture.md) |
| Network | Encrypted connections on the local network; out to the cloud provider only for what Decision 13 allows | `security-https-local`, `privacy-stays-on-laptop` |

## 5. Data

What is stored and for how long: [`12-data-design-erd.md`](12-data-design-erd.md). The datasets: [`16-data-management-plan.md`](16-data-management-plan.md).

## 6. Counts

| Feature | Must | Should | Could | Total |
|---|---|---|---|---|
| Which one is mine (`mine-…`) | 5 | 2 | 0 | 7 |
| Where did I leave it (`where-…`) | 4 | 2 | 0 | 6 |
| Teach a new item (`teach-…`) | 5 | 1 | 1 | 7 |
| Reminders (`remind-…`) | 6 | 1 | 0 | 7 |
| Faces and people (`faces-…`) | 5 | 1 | 0 | 6 |
| Voice and commands (`voice-…`) | 10 | 0 | 0 | 10 |
| Did I do it today (`did-i-…`) | 0 | 4 | 0 | 4 |
| Forget (`forget-…`) | 3 | 2 | 1 | 6 |
| Video search (`video-…`) | 0 | 3 | 0 | 3 |
| Screens (`screen-…`) | 8 | 3 | 0 | 11 |
| Data (`data-…`) | 8 | 2 | 0 | 10 |
| Training ladder (`train-…`) | 13 | 2 | 0 | 15 |
| Ask about what I see (`ask-…`) | 6 | 3 | 0 | 9 |
| **Total** | **73** | **26** | **2** | **101** |

## 7. Not in this project

Hand tracking and the "packed into the bag" rule; training our own face, speech or language models; streaming video to the cloud; sending audio, faces or memory to the cloud; accounts for several users; native phone apps.
