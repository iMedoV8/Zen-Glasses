# Zen Glasses — the approved design (CS366 Intro AI)

> **In short.** This is the design the team lead approved, and every other document follows it. Zen Glasses are smart glasses made from a phone in a VR box. They remember what you see, remind you based on what you look at, and answer questions about the view. The core is a model **we train** to recognise *your exact* item among near-identical lookalikes.
>
> **Changed:** the team lead chose a hybrid. The live view stays on the laptop; cloud AI is used only when the wearer asks (for "ask about what I see" and to understand voice commands), with faces blurred and audio kept on the laptop ([Decision 13 (cloud only on request)](#decisions)).
>
> **Changed again:** the project was simplified, with every feature kept ([Decision 14](#decisions)). The voice backup is now the simple rules only (no local Ollama model), the LFW face check is dropped, and the documents are merged into a few short ones.
>
> Start at [`README.md`](README.md). The build plan is [`implementation-plan.md`](implementation-plan.md).

## Background

A course project for CS366 ("Applications of ML in Solving Real-world Problems"). The goal: best project.

The course grades: the problem (10%), public, well-documented data and how we prepare it (20%), building models with several methods, tuning and cross-validation (40%), evaluation (20%), and the report (10%). The instructor rewards **training and training techniques** most. The team is 3 people with mixed skills.

We compared two earlier ideas (in `/Users/imedo/Projects/Ai project ideas/`) and chose **MemoryOS**, renamed **Zen Glasses**. We adjusted it to fit the grading and built it as Apple-Vision-style glasses from a phone in an openable VR box. All the original features stay **except hand tracking**. Faces and the voice assistant stay in the core.

## The idea in one line

Glasses that remember what you see and remind you based on what you're looking at, powered by a model **we train** to recognise *your exact* item among near-identical lookalikes, plus a cloud AI you can ask about anything in view.

## Features

| Feature | Example | What does the work |
|---|---|---|
| Which one is mine? | 4 identical bottles; only yours gets a glass label. A switch shows the untrained model for comparison | **Our trained model** (it turns each picture into a fingerprint and compares them) |
| Where did I leave it? | "Where are my keys?" → "Last seen on the shelf, 14:28" + snapshot | A log of sightings, using our model |
| Teach a new item | "This is my charger" → recognised from about 10 pictures, no retraining | Our model (it works on things it never saw in training) |
| Item reminders | Look at your bag → a "Pack the charger" card, read aloud | Our model + saved reminders |
| People: naming, "who did I see?", person reminders | "This is Dr. X" → the name follows the face; a reminder fires when they come back | Ready-made OpenCV face models (YuNet finds faces, SFace recognises them); learned from a few pictures |
| Voice assistant | "Remind me to ask Dr. X about the deadline" | faster-whisper turns speech into text on the laptop; a cloud language model picks the command; simple rules are the backup |
| Ask about what I see | "Zen, what is this?" / "Read this sign" / "Translate this menu" → spoken answer | A ready-made cloud vision model; one face-blurred picture per question |
| Did I do it today? | "Did I take my medicine?" → "Seen held up close at 8:14" + snapshot | Sightings + a rule: held up close for 2 seconds or more (**replaces hand tracking**) |
| Forget | "Forget Dr. X" → all their data deleted | The database |
| Video search | Upload a walk-through video, ask where something was | Our model on the video (a first version exists in the prototype) |

**Cut:** MediaPipe hand tracking and the "packed into the bag" rule (fragile, and not about training).

## The trained core: the training ladder (the 40%)

The training data is **Stanford Online Products** (SOP): public and documented, 120,000 images of 22,600 products, and the products used for testing never appear in training. Each **rung** of the ladder adds one technique and measures what it adds:

0. ResNet-18 trained **from scratch** with triplet loss (shows what a pretrained start is worth, and counts as our own training).
1. Frozen DINOv2-small + nearest neighbour (baseline A; a first version exists).
2. Frozen features + logistic regression (baseline B; a first version exists).
3. Fine-tune the last 2 blocks with triplet loss and random triplets (a first version exists).
4. + batch-hard mining (train on the hardest lookalikes in each batch).
5. Compare losses: contrastive, triplet, multi-similarity, ArcFace, SupCon.
6. Fine-tuning style: last 2 blocks, the whole model, or LoRA; with and without layer-wise learning-rate decay.
7. "Head-camera" augmentation: motion blur, low light, tilt, shifted crops.
8. A second training stage on our own lookalike dataset.

Settings (hyperparameters) are tuned with Optuna. Cross-validation splits by product for the public data and by recording session for our own data.

**Words used here:**
- **Frozen**: a ready-made model used as-is, without changing its weights.
- **Triplet loss**: training on three pictures at a time (an item, the same item again, a different item), pulling the matching pair together.
- **Fine-tuning**: continuing to train a ready-made model on our task.
- **LoRA**: training small add-on layers instead of the whole model.
- **Layer-wise learning-rate decay**: changing early layers less than later ones.
- **Augmentation**: making extra training pictures by blurring, darkening or tilting real ones.
- **Optuna**: a tool that tries settings automatically.
- **Cross-validation**: repeating training on different splits to check the result is stable.

## Data (the 20%)

| Dataset | What it is for | Preparation we show |
|---|---|---|
| Stanford Online Products | Training, validation, and testing on unseen products | Balanced batches (a few products, a few pictures each), resizing, splits with no product in two places |
| **Zen Lookalikes** (ours, published with a datasheet on Hugging Face or Kaggle) | Second training stage + a real-world test | Video → pictures, object crops with YOLO-World, removing blurry crops (sharpness score), removing near-duplicates (picture fingerprints), splits by recording session so nothing leaks |
| Headset clips (ours) | Testing on footage filmed through the glasses | Labelled first-person walk-throughs |
| Voice command set (ours, about 50 sentences) | Testing the assistant | What was said + which command was meant |

## Evaluation (the 20%)

| Question | How we measure it |
|---|---|
| Which rung helps, and how much? | Recall@1/5 and MAP@R on unseen SOP products, our test session and headset clips; per rung, with confidence intervals |
| Does it survive footage from a moving head? | The gap between clean and headset Recall@1, per rung |
| Does it learn new items without retraining? | Learning held-out objects from a few pictures: ours vs pretrained |
| Do item reminders fire on the right lookalike? | 40 tries: right / wrong / missed, trained vs untrained |
| Faces | Teammates in new rooms; strangers must never trigger |
| Where did I leave it? | 5 objects placed, one walk-through, right place + snapshot |
| Did I do it today? | 30 scripted actions, including decoys (a glance vs holding up close) |
| Voice assistant | 50 sentences: right command? cloud model vs simple rules; word error rate (how many words were misheard) |
| Ask about what I see | About 30 questions: right / wrong / refused; answer time; faces blurred in every sent picture |
| Speed | Pictures handled per second; time until a reminder pops up |

**Recall@1** = how often the right item comes first; **MAP@R** = a stricter ranking score; a **confidence interval** shows how much a number could move by chance.

## System

The phone in the VR box runs the `/headset` page: a stereo camera view with frosted-glass, visionOS-style cards attached to objects, plus spoken replies. It sends about 4 pictures a second over a live connection (WebSocket) to the laptop app, the "brain" (built with FastAPI). The brain runs YOLO-World (finds objects) → our model (says which one); YuNet + SFace for faces; keeps sightings and reminders in SQLite (a small database file); and turns speech into text locally, then asks a cloud language model for the command, with simple rules as the backup. Labels and alerts go back to the phone.

Only when the wearer asks, one face-blurred picture and the question go to a cloud vision model ("ask about what I see"); the live stream never leaves the laptop. The `/audience` page on the projector mirrors the view, with confidence scores, the sightings log and the trained/untrained switch. The pages are built with Next.js and use HTTPS on the local Wi-Fi. The headset is a phone in an openable VR box (open the cover or cut a camera hole; keep the screen awake). The headset view follows Cardboard practice: the same true-size camera picture in both eyes, each centred on its lens, a tap on the screen to talk ([Decision 15 (headset view like Cardboard)](#decisions)). How it all fits together: [system](system.md).

## Reuse (already built, tested on fake data)

In `/Users/imedo/Projects/Ai project ideas/`: `src/model.py` (triplet model), `src/train.py`, `src/evaluate.py` (baselines A and B), `src/crop.py` + `src/detect.py` (cropping with YOLO-World), `src/memory.py` (sightings, last seen), `src/embed_animation.py` ("watch it learn"), `app/app.py` (Streamlit lab app), `scripts/make_fake_data.py`. These move into `/Users/imedo/Projects/IntroAiProject/` as the starting point.

## Build order (protects the graded core first)

1. Training ladder on SOP and our lookalike recordings (data first, then the models).
2. Sightings log → where is it, teach a new item, item reminders, forget.
3. Faces: naming, who did I see, person reminders.
4. Voice assistant (typing always works as a backup) and ask about what I see.
5. "Did I do it today?" rule.
6. Headset and Vision-style screen polish, backup video, two full rehearsals.

Team split (three people): the team lead does the training ladder and the laptop app (faces, sightings, reminders, voice, cloud) · the data worker does data and evaluation · the screens worker does screens, headset, demo and report. Details: [build plan](implementation-plan.md#1-who-does-what).

## Risks and backups

- **Phone streaming lag** → lower resolution, 2–3 pictures a second, the laptop webcam as backup glasses.
- **Voice misunderstood** → simple rules, plus typing.
- **No internet in the demo room** → cloud features off; everything trained still works.
- **Faces in bad light** → learn faces in several rooms; report it honestly.
- **Phone overheating** → the phone only shows the camera and sends pictures; the AI runs on the laptop. (Orion Vision OS, which runs its AI models on the phone, reports reaching "severe" heat in 1½ to 3 minutes.) Short sessions; charge between sessions, not while streaming (charging heats the battery).
- **Eye strain or motion sickness in the box** → picture centred on each lens at true size; lens correction if the quick test shows it is needed.
- **Running late** → drop features from the end of the build order; the training ladder is never cut.

## How we check each milestone

Each milestone produces something we can check:
- **Data ready:** SOP preparation statistics and sample crops.
- **Training ladder done:** a results table with one row per ladder rung on all three test sets.
- **Evaluation done:** the evaluation tables above.
- **Before the presentation:** a demo that runs twice in a row with the headset on, plus the backup video.

## Decisions

The main choices and why, one line each. The full earlier write-ups are in [`archive/adr/`](archive/adr/README.md).

| Decision | What we chose | Why | Status |
|---|---|---|---|
| Decision 1 | Deep metric learning (fingerprints + nearest neighbour), not a normal classifier | New items without retraining; can say "not sure" | Accepted |
| Decision 2 | DINOv2-small as the main backbone | Strong pretrained features, small enough for a laptop | Accepted |
| Decision 3 | Stanford Online Products as the public training set | Public, documented, many lookalike products; unseen products in the test set | Accepted |
| Decision 4 | Everything on the laptop | — | Replaced by Decision 13 |
| Decision 5 | FastAPI brain with a WebSocket and one picture in flight | Simple Python server; pictures never pile up | Accepted |
| Decision 6 | Next.js for the headset, audience and memory pages | Good structure for three pages with live updates | Accepted |
| Decision 7 | SQLite for the memory | One file, no server, easy to delete completely | Accepted |
| Decision 8 | Local language model with a fixed-command backup | — | Replaced by Decision 13 |
| Decision 9 | Cut hand tracking; "held up close for 2 seconds" rule instead | Hand tracking was fragile and not about training | Accepted |
| Decision 10 | uv, ruff, pytest and GitHub Actions | One fast tool for environments; standard checks | Accepted |
| Decision 11 | Where the training ladder runs: laptop, free cloud notebook or lab GPU | Decided after quick test "Training time"; never upload faces or voices | Proposed |
| Decision 12 | The phone's browser in a VR box, not a native app | No app store, works on Android and iPhone | Accepted |
| Decision 13 | **Cloud only on request**: the live loop stays on the laptop; command text goes to a cloud language model, and one face-blurred picture goes to a cloud vision model only when the wearer asks | Smarter answers without streaming anyone's face or voice to the cloud | Accepted |
| Decision 14 | **Simplify the project, keep every feature**: voice backup is simple rules only (no Ollama); no LFW face check; e2e browser tests optional; no Word exports; the OpenAPI file replaced by the endpoint table in [system](system.md); documents merged; lighter spec-kit | The team is students; less to learn, install and maintain | Accepted |
| Decision 15 | **Headset view like Cardboard**: both eyes show the same camera picture at about true size, each centred on its lens (eye-spacing setting); cards in the same place in both eyes, smoothed and hidden while the head turns fast; a tap anywhere talks; lens correction only if a quick test shows discomfort | Learned from the open-source CardboardXR project ([github.com/brenpoly/CardboardXR](https://github.com/brenpoly/CardboardXR)) and Google's Cardboard SDK: a stretched, off-centre picture causes double images and motion sickness | Accepted |

**Decision 13 rules** (the cloud gate):
1. Only two things may leave the laptop: command text (to the cloud language model) and one picture per explicit "ask" (to the cloud vision model).
2. Every detected face is blurred first; the picture is at most 1024 px with metadata removed. If face detection fails, nothing is sent.
3. At most one ask every 3 seconds; never a stream.
4. The cloud vision model gets no tools; its answer is only shown and spoken.
5. Timeouts: 5 seconds for the language model (then the simple rules), 8 seconds for an ask.
6. One setting, `cloud_enabled`, turns all cloud use off; everything else keeps working.
7. The API key lives in `ZEN_CLOUD_API_KEY` (environment or a git-ignored `.env`), never in code; the account has a spending limit.
8. Tests use a fake provider and never call a paid model. Which provider: chosen by quick test "Cloud provider".

