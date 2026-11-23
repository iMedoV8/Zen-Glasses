# 01 — Glossary

Every term, abbreviation, metric and name used in the Zen Glasses documents, code and report. Use these words exactly; a new term is added here first.

## Product and features

| Term | Meaning |
|---|---|
| **Zen Glasses** | The product: a phone in an openable VR box, used as smart glasses, plus the laptop that does the AI work |
| **Headset view** | The `/headset` web page on the phone inside the VR box: stereo camera view with glass cards |
| **Audience view** | The `/audience` web page on the projector: the wearer's view plus confidence scores, logs and the trained/untrained switch |
| **Memory view** | The `/memory` web page on the laptop: lists of items, people, sightings and reminders |
| **Glass card** | A frosted, translucent label in the Vision style, anchored to a detected item or person |
| **Brain** | The laptop backend (FastAPI) that runs all models and stores the memory |
| **Lab app** | The Streamlit app from the prototype, used for experiments and the "watch it learn" animation |
| **Which one is mine?** | Feature: among lookalikes, only the wearer's item gets a glass card |
| **Where did I leave it?** | Feature: answers with the last sighting of an item (time, place, snapshot) |
| **Teach it a new item** | Feature: enrol a new item from about 10 frames, with no retraining |
| **Object reminder** | A note shown and spoken when a named item is recognised |
| **People reminder** | A note shown and spoken when a named, enrolled person is recognised |
| **Who did I see?** | Feature: lists enrolled people seen today with times |
| **Did I do it today?** | Feature: answers whether an item was held up close (≥ 2 s) today, with the snapshot |
| **Forget** | Feature: deletes everything about a person or item |
| **Video search** | Feature: upload a recorded video and ask where an item appeared |
| **Trained/untrained switch** | Demo control that swaps our fine-tuned model for the frozen pretrained one |

## Data and memory

| Term | Meaning |
|---|---|
| **Entity** | Anything the memory knows: a person or an item |
| **Item** | A physical object owned by the wearer (bottle, keys, charger) |
| **Lookalike group** | A set of items that look almost the same (four similar bottles) |
| **Enrolment** | Storing example embeddings for a new person or item so it can be recognised |
| **Example** | One stored embedding (plus crop) of an entity |
| **Gallery** | All examples the matcher compares against |
| **Sighting** | One confident recognition of an entity at a time, with a snapshot; the unit of memory |
| **Snapshot** | A small JPEG of the frame at a sighting or event (about 640 px) |
| **Up-close event** | An item seen large in the frame for 2 s or more; the stand-in for "handled" |
| **Capture session** | One continuous connection of a device (headset, laptop camera, uploaded video) |
| **Consent record** | A note that a person agreed to be enrolled, with the date |

## Machine learning

| Term | Meaning |
|---|---|
| **Instance-level recognition** | Recognising one specific physical object, not just its category |
| **Deep metric learning** | Training a network so that distances between embeddings reflect similarity |
| **Embedding** | The vector a model outputs for an image (here L2-normalised) |
| **Backbone** | The main network (DINOv2-small, ResNet-18) |
| **Projection head** | The small layer that maps backbone features to the embedding |
| **Training ladder** | Rungs 0–8: each adds one training technique and is measured against the rung before |
| **Rung** | One step of the ladder (see [`15-ml-system-design.md`](15-ml-system-design.md)) |
| **Frozen** | Weights not updated during training |
| **Fine-tuning** | Updating some or all pretrained weights on our task |
| **Linear probe** | A linear classifier (logistic regression) trained on frozen features |
| **Triplet loss** | Pulls an anchor towards a positive and away from a negative by a margin |
| **Contrastive loss** | Pulls positive pairs together, pushes negative pairs beyond a margin |
| **Multi-similarity loss** | Weights pairs by several similarities at once (Wang et al., 2019) |
| **ArcFace** | Additive angular margin loss over class centres (Deng et al., 2019) |
| **SupCon** | Supervised contrastive loss (Khosla et al., 2020) |
| **Hard-negative mining** | Choosing the most confusing negatives in a batch |
| **Batch-hard** | For each anchor, the hardest positive and hardest negative in the batch (Hermans et al., 2017) |
| **P×K batch** | A batch with P classes and K images per class |
| **LoRA** | Low-Rank Adaptation: trains small low-rank matrices added to frozen weights |
| **Layer-wise learning-rate decay (LLRD)** | Smaller learning rates for earlier layers |
| **Head-camera augmentation** | Synthetic motion blur, low light, tilt and crop jitter that mimic headset footage |
| **Stage 2** | Further fine-tuning on our own Zen Lookalikes data after training on SOP |
| **Domain shift** | Difference between training images and test images (clean product photos vs headset frames) |
| **Few-shot enrolment** | Adding a new class from a handful of examples without retraining |
| **Confidence threshold** | The similarity above which the glasses name an entity; below it they say "not sure" |
| **Cross-validation (CV)** | Repeated train/validation splits: class folds for SOP, session folds for our data |
| **Leakage** | Test (or validation) data influencing training or tuning |

## Metrics

| Term | Meaning |
|---|---|
| **Recall@K** | Share of queries whose K nearest neighbours contain at least one image of the same class |
| **Lookalike Recall@1** | Recall@1 counted only on queries from lookalike groups |
| **MAP@R** | Mean average precision at R, where R is the number of relevant items (Musgrave et al., 2020) |
| **95% CI** | 95% confidence interval, by bootstrap over queries unless stated |
| **Correct / wrong / missed** | Outcomes of a reminder trial: fired on the right entity / fired on another entity / did not fire |
| **WER** | Word error rate of speech recognition |
| **Intent accuracy** | Share of spoken or typed commands turned into the right action |
| **FPS** | Frames processed per second by the brain |
| **Trigger latency** | Time from an entity entering the view to its reminder being shown |

## Datasets

| Term | Meaning |
|---|---|
| **SOP** | Stanford Online Products (Song et al., 2016): 120,053 images of 22,634 products, class-disjoint train/test |
| **Zen Lookalikes** | Our dataset: phone videos of lookalike items in several rooms, released with a datasheet |
| **Headset clips** | Our first-person walk-throughs recorded through the headset; an egocentric test set |
| **LFW** | Labeled Faces in the Wild: used only to check the pretrained face model |
| **Voice command set** | Our ~50 written and spoken commands with intended actions, for evaluating the assistant |
| **Fake data** | Synthetic data from `scripts/make_fake_data.py`, used for the pipeline smoke test |

## Pretrained components

| Term | Meaning |
|---|---|
| **DINOv2-small** | Self-supervised ViT-S/14 backbone (Oquab et al., 2023), 384-dimensional features |
| **YOLO-World** | Open-vocabulary object detector prompted with words (Cheng et al., 2024) |
| **YuNet** | Small face detector in OpenCV |
| **SFace** | Face recognition model in OpenCV, 128-dimensional embeddings |
| **faster-whisper** | Fast local implementation of OpenAI Whisper for speech to text |
| **Ollama** | Local runner for small language models, used for tool calling |
| **Fixed-command fallback** | Rule-based parser for the known command phrases, used when the language model fails |

## Engineering and process

| Term / abbreviation | Meaning |
|---|---|
| **ADR** | Architecture Decision Record ([`adr/`](adr/)) |
| **API** | Application programming interface; here the FastAPI REST and WebSocket endpoints |
| **arc42** | Architecture documentation template used in [`09-architecture.md`](09-architecture.md) |
| **C4** | Context, Container, Component, Code diagrams |
| **CI** | Continuous integration (`.github/workflows/checks.yml`) |
| **DFD** | Data-flow diagram |
| **DPIA** | Data protection impact assessment |
| **ERD** | Entity-relationship diagram |
| **FR / NFR** | Functional / non-functional requirement; IDs `FR-AREA-NNN`, `NFR-AREA-NNN` |
| **LINDDUN** | Privacy threat categories: Linking, Identifying, Non-repudiation, Detecting, Data disclosure, Unawareness, Non-compliance |
| **MoSCoW** | Must, Should, Could, Won't priorities |
| **RACI** | Responsible, Accountable, Consulted, Informed |
| **RTM** | Requirements traceability matrix ([`08-requirements-traceability-matrix.md`](08-requirements-traceability-matrix.md)) |
| **SDD** | Software design description ([`11-software-design-description.md`](11-software-design-description.md)) |
| **SRS** | Software requirements specification ([`04-software-requirements-specification.md`](04-software-requirements-specification.md)) |
| **STRIDE** | Security threat categories: Spoofing, Tampering, Repudiation, Information disclosure, Denial of service, Elevation of privilege |
| **Spec-kit** | The spec → plan → tasks → implement workflow in `.specify/` |
| **Team lead** | The person who maintains the repository and owns decisions |
| **WBS** | Work breakdown structure |
| **WS** | WebSocket |

## Requirement ID areas

| Prefix | Area |
|---|---|
| `FR-REC` | Recognition: which one is mine |
| `FR-MEM` | Memory: sightings and where did I leave it |
| `FR-ENR` | Enrolment: teach a new item or person |
| `FR-REM` | Reminders |
| `FR-FAC` | Faces and people |
| `FR-VOI` | Voice assistant and commands |
| `FR-DID` | Did I do it today? |
| `FR-FGT` | Forget and retention |
| `FR-VID` | Video search |
| `FR-UI` | Headset, audience and memory views |
| `FR-DATA` | Data acquisition and preprocessing |
| `FR-ML` | Training ladder and evaluation |
| `NFR-PERF` | Performance |
| `NFR-PRIV` | Privacy |
| `NFR-SEC` | Security |
| `NFR-REL` | Reliability |
| `NFR-USE` | Usability |
| `NFR-REPRO` | Reproducibility of experiments |
| `NFR-MAIN` | Maintainability |
| `NFR-PORT` | Portability |
