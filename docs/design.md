# Zen Glasses — final project design (CS366 Intro AI)

> The full documentation set built from this design (requirements, architecture, data, ML, test and project plans) is mapped in [`README.md`](README.md).

## Context
Course project for CS366 ("Applications of ML in Solving Real-world Problems"). Goal: win best project.
Grading: problem 10% · public, well-documented data + preprocessing 20% · model building (several algorithms,
tuning, cross-validation) 40% · evaluation 20% · report 10%. The instructor rewards **training and training techniques**.
Team: 3 people, mixed skill. Time is not a constraint.

After comparing the two earlier ideas (in `/Users/imedo/Projects/Ai project ideas/`), the choice is the **MemoryOS** idea, renamed **Zen Glasses**,
fixed for the rubric and built as Apple-Vision-style glasses from a phone in an openable VR box. All of the original
features stay **except hand tracking**. Faces and the voice assistant stay in the core.

## The idea in one line
Glasses that remember what you see and remind you based on what you're looking at, powered by a model **we train**
to recognise *your exact* item among near-identical lookalikes.

## Features (final)
| Feature | Example | Model behind it |
|---|---|---|
| Which one is mine? | 4 lookalike bottles; only yours gets a glass label; trained/untrained toggle | **Our trained embedding model** |
| Where did I leave it? | "Where are my keys?" → "Last seen on the shelf, 14:28" + snapshot | Sightings log on our model |
| Teach it a new item | "This is my charger" → recognised from ~10 frames, no retraining | Our model (unseen-class generalisation) |
| Object reminders | Look at your bag → "Pack the charger" card, read aloud | Our model + reminders table |
| People: naming, "who did I see?", people reminders | "This is Dr. X" → name follows the face; reminder fires when they return | OpenCV YuNet + SFace (pretrained), few-shot enrolment |
| Voice assistant | "Remind me to ask Dr. X about the deadline" | faster-whisper (speech→text) + Ollama tool calling, regex fallback |
| Did I do it today? | "Did I take my medicine?" → "Yes, held up close at 8:14" + snapshot | Sightings + "up close ≥2 s" rule (**replaces hand tracking**) |
| Forget | "Forget Dr. X" → all data deleted | Database |
| Video search | Upload a walk-through video, ask where something was | Already built |

**Cut:** MediaPipe hand tracking and the "packed into bag" rule (fragile, not training).

## The trained core: the training ladder (the 40%)
Training data: **Stanford Online Products** (public, documented: 120k images, 22.6k products, train/test classes
disjoint). Each rung is one added technique with its measured gain:
0. ResNet-18 trained **from scratch** with triplet loss (shows what pretraining buys; covers "own training")
1. Frozen DINOv2-small + nearest neighbour (baseline A, built)
2. Frozen features + logistic regression (baseline B, built)
3. Fine-tune last 2 blocks + triplet loss, random triplets (built)
4. + batch-hard negative mining
5. Loss comparison: contrastive · triplet · multi-similarity · ArcFace · SupCon
6. Fine-tuning style: last 2 blocks · full · LoRA; layer-wise learning-rate decay
7. "Head-camera" augmentation: motion blur, low light, tilt, crop jitter
8. Second stage on our own lookalike dataset

Hyperparameters tuned with Optuna; cross-validation over class folds (public data) and recording sessions (own data).

## Data (the 20%)
| Dataset | Role | Preprocessing to show |
|---|---|---|
| Stanford Online Products | Train / validate / unseen-class test | class-balanced P×K batches, resize/normalise, class-disjoint splits |
| **Zen Lookalikes** (ours, released publicly with a datasheet on Hugging Face/Kaggle) | Stage-2 training + real-world test | video→frames, YOLO-World crops, blur filter (Laplacian variance), near-duplicate removal (perceptual hash), session-based splits against leakage |
| Headset clips (ours) | Egocentric domain-shift test | labelled first-person walk-throughs |
| LFW (public) | Face verification check of the pretrained face model | standard pairs protocol |
| Voice command set (ours, ~50 sentences) | Assistant evaluation | transcripts + intended action labels |

## Evaluation (the 20%)
| Question | Measure |
|---|---|
| Which training rung helps, and how much? | Recall@1/5, MAP@R on SOP unseen classes, own test session, headset clips; per rung, with CIs |
| Does it survive head-mounted footage? | Gap between clean and headset Recall@1 per rung |
| Learns new items without retraining? | Few-shot enrolment of held-out objects: ours vs pretrained |
| Object reminders fire on the right lookalike? | 40 trials: correct / wrong / missed, trained vs untrained |
| Faces | LFW verification accuracy; enrolled teammates in new rooms; strangers must not trigger |
| Where did I leave it? | 5 objects placed, one walk-through, correct place + snapshot |
| Did I do it today? | 30 scripted actions incl. decoys (glance vs hold up close) |
| Voice assistant | 50 sentences: correct action, Ollama vs regex fallback; word error rate |
| Speed | frames/s; trigger-to-pop-up latency |

## System
Phone in VR box (`/headset`: stereo view, frosted-glass visionOS-style cards anchored to objects, speech output) →
frames ~4/s over WebSocket → laptop FastAPI "brain" (YOLO-World → our model; YuNet+SFace; sightings/reminders in
SQLite; whisper + Ollama) → labels and alerts back. `/audience` page on the projector mirrors the view plus
confidence scores, sightings log and the trained/untrained switch. Next.js frontend, HTTPS on local Wi-Fi.
Headset hardware as in the old PLAN.md (open the cover or cut a camera hole; power bank; Wake Lock).

## Reuse (existing, tested on fake data)
`/Users/imedo/Projects/Ai project ideas/`: `src/model.py` (triplet model), `src/train.py`, `src/evaluate.py`
(baselines A/B), `src/crop.py` + `src/detect.py` (YOLO-World cropping), `src/memory.py` (sightings / last seen),
`src/embed_animation.py` ("watch it learn"), `app/app.py` (Streamlit lab app), `scripts/make_fake_data.py`.
Move these into `/Users/imedo/Projects/IntroAiProject/` as the starting point.

## Build order (protects the graded core first)
1. Training ladder on SOP + own lookalike recordings (milestones wk6 data, wk11 models)
2. Sightings log → where is / teach new item / object reminders / forget
3. Faces: naming, who did I see, people reminders
4. Voice assistant (typing path always works as fallback)
5. "Did I do it today?" rule
6. Headset + Vision-style UI polish, backup video, two full rehearsals
Team split: ML ladder + evaluation · perception + backend (faces, sightings, reminders, voice) · frontend + headset + report.

## Risks and fallbacks
Phone streaming lag → lower res, 2–3 fps, laptop webcam as backup glasses. Whisper/Ollama misfire → regex fallback +
typing. Faces in bad light → enrol in several rooms; report honestly. Phone overheating → short sessions, power bank.
Running late → features fall back in reverse build order; the training ladder is never cut.

## Verification
Each milestone produces a checkable artifact: SOP preprocessing stats + sample crops (wk6); a results table with one row
per ladder rung on all three test sets (wk11); the evaluation tables above (wk12); a demo that runs twice in a row with
the headset on, plus the backup video (before presentation).
