# Zen Glasses — the approved design (CS366 Intro AI)

> **In short.** This is the design the team lead approved, and every other document follows it. Zen Glasses are smart glasses made from a phone in a VR box. They remember what you see, remind you based on what you look at, and answer questions about the view. The core is a model **we train** to recognise *your exact* item among near-identical lookalikes.
>
> **Changed:** the team lead chose a hybrid. The live view stays on the laptop; cloud AI is used only when the wearer asks (for "ask about what I see" and to understand voice commands), with faces blurred and audio kept on the laptop ([Decision 13 (cloud only on request)](#decisions)).
>
> **Changed again:** the project was simplified, with every feature kept ([Decision 14](#decisions)). The voice backup is now the simple rules only (no local Ollama model), the LFW face check is dropped, and the documents are merged into a few short ones.
>
> **Changed a third time** (after the team lead's review of the open questions): training runs in Kaggle or Colab notebooks and the trained model runs on the laptop ([Decision 11](#decisions)); the cloud may now get command audio, unblurred "ask" pictures and memory records as answer context, on free tiers ([Decision 13](#decisions)); the pages are plain web pages served by the brain ([Decision 16](#decisions)); the headset is an iPhone ([Decision 17](#decisions)); learning a face no longer asks for consent ([Decision 18](#decisions)); and the backbone is picked by a quick test.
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
| Voice assistant | "Remind me to ask Dr. X about the deadline" | Cloud speech-to-text turns speech into text (faster-whisper on the laptop is the backup); a cloud language model picks the command; simple rules are the backup |
| Ask about what I see | "Zen, what is this?" / "Read this sign" / "Translate this menu" → spoken answer | A ready-made cloud vision model; one picture per question |
| Did I do it today? | "Did I take my medicine?" → "Seen held up close at 8:14" + snapshot | Sightings + a rule: held up close for 2 seconds or more (**replaces hand tracking**) |
| Forget | "Forget Dr. X" → their data and the pictures where they were recognised are deleted ([Decision 22](#decisions)) | The database |
| Video search | Upload a walk-through video, ask where something was | Our model on the video (a first version exists in the prototype) |

**Cut:** MediaPipe hand tracking and the "packed into the bag" rule (fragile, and not about training).

## The trained core: the training ladder (the 40%)

The training data is **Stanford Online Products** (SOP): public and documented, 120,000 images of 22,600 products, and the products used for testing never appear in training. Each **rung** of the ladder adds one technique and measures what it adds:

0. ResNet-18 trained **from scratch** with triplet loss (shows what a pretrained start is worth, and counts as our own training).
1. Frozen DINOv3-small + nearest neighbour (baseline A; a first version exists).
2. Frozen features + logistic regression (baseline B; a first version exists).
3. Fine-tune the last 2 blocks with triplet loss and random triplets (a first version exists).
4. + batch-hard mining (train on the hardest lookalikes in each batch).
5. Compare losses: contrastive, triplet, multi-similarity, ArcFace, SupCon.
6. Fine-tuning style: last 2 blocks, the whole model, or LoRA; with and without layer-wise learning-rate decay; then the winner blended with the original DINOv3 weights ([Decision 24 (training for moved items)](#decisions)).
7. "Head-camera" augmentation: motion blur, low light, tilt, shifted crops, plus new room backgrounds and lamp colours (Decision 24).
8. A second training stage on the public CORe50 objects, filmed in many places (Decision 24).

Settings (hyperparameters) are tuned with Optuna. Cross-validation splits by product for SOP and by recording session for CORe50. Rungs 6–8 pick their winner by the average of SOP validation and a **moved-item check** (teach an item in one place, find it in another; Decision 24).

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
| **CORe50** (public: 50 household objects in 10 kinds, each filmed in 11 places) | Moved-item check, second training stage (rung 8), and a test on places never seen | Splits by recording session so nothing leaks; 3 sessions kept for the test ([Decision 24](#decisions)) |
| **PODS** (public: 100 household objects) | A final test with cluttered backgrounds and new poses | Scored once at the end; never picks a model |
| Room backgrounds (public: ARKitScenes frames and Hypersim renders) | New backgrounds for rung 7's training pictures | Photos with a person or a face removed by our own detectors; never shared |
| Headset clips (ours) | Testing on footage filmed through the glasses | Labelled first-person walk-throughs |
| Voice command set (ours, about 50 sentences) | Testing the assistant | What was said + which command was meant |

## Evaluation (the 20%)

| Question | How we measure it |
|---|---|
| Which rung helps, and how much? | Recall@1/5 and MAP@R on unseen SOP products, CORe50's test places, PODS and headset clips; per rung, with confidence intervals |
| Does it still find an item after it moves? | Teach in one CORe50 place, find in others; the gap between SOP and this check, per rung |
| Does it survive footage from a moving head? | The gap between clean and headset Recall@1, per rung |
| Does it learn new items without retraining? | Learning held-out objects from a few pictures: ours vs pretrained |
| Do item reminders fire on the right lookalike? | 40 tries: right / wrong / missed, trained vs untrained |
| Faces | Teammates in new rooms; strangers must never trigger |
| Where did I leave it? | 5 objects placed, one walk-through, right place + snapshot |
| Did I do it today? | 30 scripted actions, including decoys (a glance vs holding up close) |
| Voice assistant | 50 sentences: right command? cloud model vs simple rules; word error rate (how many words were misheard) |
| Ask about what I see | About 30 questions: right / wrong / refused; answer time |
| Speed | Pictures handled per second; time until a reminder pops up |

**Recall@1** = how often the right item comes first; **MAP@R** = a stricter ranking score; a **confidence interval** shows how much a number could move by chance.

## System

The iPhone in the VR box runs the `/headset` page as a Home Screen web app: a stereo camera view in the "mission control" helmet look ([Decision 22 (helmet look and one-scan connect)](#decisions)), plus spoken replies. The wearer's own things get a pink outline with their name, score and which model named them; everything else the detector finds gets thin white corner brackets with its kind; a dark glass strip at the top shows the link, pictures per second, delay, the active model and whether the cloud is on. To start, the laptop opens the brain's main address, which shows a QR code; the phone scans it once, pairs and opens the headset view, and the laptop shows "phone connected". It sends about 4 pictures a second over a live connection (WebSocket) to the laptop app, the "brain" (built with FastAPI). The brain runs YOLO-World (finds objects) → our model (says which one); YuNet + SFace for faces; keeps sightings and reminders in SQLite (a small database file); sends the command audio to cloud speech-to-text (faster-whisper on the laptop is the backup), then asks a cloud language model for the command, with simple rules as the backup. Labels and alerts go back to the phone.

Only when the wearer asks, one picture and the question go to a cloud vision model ("ask about what I see"); questions about memory ("where are my keys?") send the matching sightings and snapshots to the cloud language model so it can write the answer. The live stream never leaves the laptop. The `/audience` page on the projector is "mission control": it mirrors the view, with confidence scores, the sightings log, people seen today, reminders and the trained/untrained switch. The pages are plain HTML, CSS and JavaScript served by the brain itself, over HTTPS on the local Wi-Fi (a local certificate made with mkcert, trusted once on the iPhone). The headset is a phone in an openable VR box (open the cover or cut a camera hole; keep the screen awake). The headset view follows Cardboard practice: the same true-size camera picture in both eyes, each centred on its lens, a tap on the screen to talk ([Decision 15 (headset view like Cardboard)](#decisions)). How it all fits together: [system](system.md).

## Reuse (already built, tested on fake data)

In `/Users/imedo/Projects/Ai project ideas/`: `src/model.py` (triplet model), `src/train.py`, `src/evaluate.py` (baselines A and B), `src/crop.py` + `src/detect.py` (cropping with YOLO-World), `src/memory.py` (sightings, last seen), `src/embed_animation.py` ("watch it learn"), `app/app.py` (Streamlit lab app), `scripts/make_fake_data.py`. These move into `/Users/imedo/Projects/IntroAiProject/` as the starting point.

## Build order (protects the graded core first)

1. Training ladder on SOP and the public CORe50 objects (data first, then the models).
2. Sightings log → where is it, teach a new item, item reminders, forget.
3. Faces: naming, who did I see, person reminders.
4. Voice assistant (typing always works as a backup) and ask about what I see.
5. "Did I do it today?" rule.
6. Headset and screen polish in the helmet look (Decision 22), backup video, two full rehearsals.

Team split (three people): the team lead does the training ladder and the laptop app (faces, sightings, reminders, voice, cloud) · the data worker does data and evaluation · the screens worker does screens, headset, demo and report. Details: [build plan](implementation-plan.md#1-who-does-what).

## Risks and backups

- **Phone streaming lag** → lower resolution, 2–3 pictures a second, the laptop webcam as backup glasses.
- **Voice misunderstood** → simple rules, plus typing.
- **No internet in the demo room** → cloud features off; everything trained still works.
- **Faces in bad light** → learn faces in several rooms; report it honestly.
- **The laptop slows down** → the demo laptop is a fanless MacBook Air, which slows itself down under constant load. Quick test "Live speed" runs 10 minutes straight and reports pictures per second at the start and the end; 2–3 pictures a second is the backup.
- **Phone overheating** → the phone only shows the camera and sends pictures; the AI runs on the laptop. (Orion Vision OS, which runs its AI models on the phone, reports reaching "severe" heat in 1½ to 3 minutes.) Short sessions; charge between sessions, not while streaming (charging heats the battery).
- **Eye strain or motion sickness in the box** → picture centred on each lens at true size; lens correction if the quick test shows it is needed.
- **Running late** → drop features from the end of the build order; the training ladder is never cut.

## How we check each milestone

Each milestone produces something we can check:
- **Data ready:** SOP preparation statistics and sample crops.
- **Training ladder done:** a results table with one row per ladder rung on all four test sets (SOP, CORe50 test sessions, PODS, headset clips) and the moved-item check.
- **Evaluation done:** the evaluation tables above.
- **Before the presentation:** a demo that runs twice in a row with the headset on, plus the backup video.

## Decisions

The main choices and why, one line each. The full earlier write-ups are in [`archive/adr/`](archive/adr/README.md).

| Decision | What we chose | Why | Status |
|---|---|---|---|
| Decision 1 | Deep metric learning (fingerprints + nearest neighbour), not a normal classifier | New items without retraining; can say "not sure" | Accepted |
| Decision 2 | DINOv3-small (timm `vit_small_patch16_dinov3.lvd1689m`, CLS token) as the main backbone for rungs 1–8; DINOv2-small stays as the comparison in quick test "Backbone" | Newest strong pretrained features, small enough for a laptop, and 196 tokens per 224-pixel picture against DINOv2's 256. Its licence (Meta's DINOv3 License) was read first: use and changes allowed; a model we give away carries the licence; the report acknowledges DINOv3 | Accepted 2026-11-28 by the team lead (changed from DINOv2-small); confirmed by [quick test "Backbone"](quick-tests/backbone.md): frozen Recall@1 on SOP validation 0.762 vs 0.703, difference +5.9 points (95% interval +5.0 to +6.8) |
| Decision 3 | Stanford Online Products as the public training set | Public, documented, many lookalike products; unseen products in the test set | Accepted |
| Decision 4 | Everything on the laptop | — | Replaced by Decision 13 |
| Decision 5 | FastAPI brain with a WebSocket and one picture in flight | Simple Python server; pictures never pile up | Accepted |
| Decision 6 | Next.js for the headset, audience and memory pages | — | Replaced by Decision 16 |
| Decision 7 | SQLite for the memory | One file, no server, easy to delete completely | Accepted |
| Decision 8 | Local language model with a fixed-command backup | — | Replaced by Decision 13 |
| Decision 9 | Cut hand tracking; "held up close for 2 seconds" rule instead | Hand tracking was fragile and not about training | Accepted |
| Decision 10 | uv, ruff, pytest and GitHub Actions | One fast tool for environments; standard checks | Accepted |
| Decision 11 | The training ladder runs in free cloud notebooks, **Kaggle or Colab**, whichever has GPU time left, or on the team lead's **Legion laptop** (NVIDIA GPU, 6 GB) for the rungs that fit (added 2026-11-28). **Amazon SageMaker training jobs** (paid) may also run rungs 5 and 6, and repeat rung 4's tuned setting on the same setup as rung 5 so the two can be compared fairly (added 2026-11-30). This does not approve any spending: no paid job starts before the team lead approves its cost. SageMaker gets only SOP's training and validation pictures, in private storage, and never the test pictures or the test list. The notebook clones the repository at one commit and saves the config, seeds and commit with the outputs; every run records its device. The finished model runs on the demo laptop (a 15-inch M5 MacBook Air) | Training takes about 40–80 hours, too long for a laptop; quick test "Training time" still measures one epoch on each; only SOP and Zen Lookalikes are uploaded for training (Decision 24 replaces Zen Lookalikes with CORe50 and the filtered backgrounds); the demo laptop cannot fit full fine-tuning (quick test "Training time"); SageMaker can train several versions at once | Accepted; SageMaker added by the team lead on 2026-11-30; rungs 7 and 8 and the upload list changed by Decision 24 |
| Decision 12 | The phone's browser in a VR box, not a native app | No app store, works on Android and iPhone | Accepted |
| Decision 13 | **Cloud on request** (changed): the live loop stays on the laptop. Command audio goes to cloud speech-to-text; command text goes to a cloud language model; one picture (not blurred) goes to a cloud vision model when the wearer asks; matching memory records and snapshots go to the language model as context when the wearer asks about memory. Free tiers are allowed | Smarter, faster answers; the team lead accepts that the provider may keep what is sent. The live stream still never leaves the laptop, and everything we trained works offline | Accepted (changed after review) |
| Decision 14 | **Simplify the project, keep every feature**: voice backup is simple rules only (no Ollama) — **changed 2026-12-04 by the team lead (task 409): a small local language model on the laptop (Qwen3-4B, 4-bit, via MLX) proposes commands, with local wake-word and speech models; it can only pick Zen's fixed commands with checked details, deleting still asks for a "yes", and the simple rules remain the backup; no cloud key is needed**; no LFW face check; e2e browser tests optional; no Word exports; the OpenAPI file replaced by the endpoint table in [system](system.md); documents merged; lighter spec-kit | The team is students; less to learn, install and maintain | Accepted |
| Decision 15 | **Headset view like Cardboard**: both eyes show the same camera picture at about true size, each centred on its lens (eye-spacing setting); cards in the same place in both eyes, smoothed and hidden while the head turns fast; a tap anywhere talks; lens correction only if a quick test shows discomfort | Learned from the open-source CardboardXR project ([github.com/brenpoly/CardboardXR](https://github.com/brenpoly/CardboardXR)) and Google's Cardboard SDK: a stretched, off-centre picture causes double images and motion sickness | Accepted |
| Decision 16 | **Plain pages served by the brain**: `/headset`, `/audience`, `/memory` and `/pair` are plain HTML, CSS and JavaScript files that FastAPI serves itself. The Streamlit lab app stays, for training only | One server, one address and one HTTPS certificate for the iPhone to trust; no Node to install, no build step, no cross-origin setup; the pages are small | Accepted |
| Decision 17 | **iPhone headset**: HTTPS from a local certificate authority made with mkcert, whose root certificate is installed once on the iPhone and fully trusted; `/headset` runs as a Home Screen web app (web manifest, standalone or fullscreen) | Safari needs HTTPS for the camera and microphone; Safari on iPhone can't make a page fullscreen, but a Home Screen web app hides the browser bars; quick test "Phone streaming" confirms both | Accepted |
| Decision 18 | **Face learning without consent**: "this is Dr. X" learns the face straight away, without asking for a "yes". People who were never learned still show as "unknown" | The team lead's choice, to keep enrolment quick | Accepted |
| Decision 19 | **Whole-picture snapshots**: a sighting's snapshot is the whole picture (at most 640 px), not only the item, so a stranger may appear in its background. Strangers are still never named, and get no fingerprint, no sighting and no snapshot of their own. Snapshots stay out of git, and those older than 7 days are deleted when the brain starts | The whole picture shows where the item was left. The team lead accepts that strangers' faces can be stored this way. Not chosen: saving only the item, covering faces (needs the face model now, and can miss faces), or no snapshots until task 307 | Accepted 2026-11-29 by the team lead (changes `faces-strangers-unknown`) |
| Decision 20 | **Teaching close-ups are kept**: the close-up pictures used to teach an item are kept on the laptop until the item is forgotten. A close-up can include a hand, or part of a stranger in its background. Strangers are still never named, and get no fingerprint, sighting, snapshot or close-up of their own. Close-ups stay out of git and are never sent to the cloud (Decision 13 does not include them) | When the object model changes, for example when zen-ft is ready, the brain can learn the items again by itself. The team lead accepts that part of a stranger can be kept longer than 7 days. Not chosen: saving only the fingerprints, or keeping the close-ups for 7 days | Accepted 2026-11-29 by the team lead (changes `faces-strangers-unknown` and `privacy-no-video-stored`) |
| Decision 21 | **How rungs 5 and 6 are run**, decided before any of their scores: up to 20 search trials for **each version** (5 losses, 10 styles); one full run for **every version**, whose validation Recall@1 chooses the winner; then 3 folds and seeds 0, 1 and 2 for the **winner only**. If SupCon wins rung 5, all 10 rung 6 versions use at most 32 × 4 pictures per batch. Within a rung, and between the rung 4 check and rung 5, the commit may change only to add new config files, documents or tests ([the exact rule](../specs/119-sagemaker-training/spec.md#decisions), decision 7). **$55** in total for the rung 4 check and rung 5 (raised from $40 on 2026-12-01, before any rung 5 job), separate from the $10 for uploads and tests. The rung 5 limits and comparison rules are in [task 125](../specs/125-rung5-tuned-configs/spec.md). This does not approve any job, and rung 6 needs its own limit. **Changed on 8 December 2026, before any rung 6 score:** rung 6 uses 10 search trials for each version (not 20; with 10, Optuna's sampler stays in its random start-up phase, so these are random searches), and its ten configs take rung 5's winner (triplet with its tuned margin), to finish the ladder by the deadline | Every version gets the same search budget. Full runs are a fairer way to choose the winner than short searches, and the final evaluation needs a full model of every version. Folds for all 15 versions would cost much more time and money. Full fine-tuning with SupCon ran out of memory at 64 × 4 in both paid tests. Tuned configs are added to git after the searches, so one commit cannot cover a whole rung. Not chosen: one commit for a whole rung, which needs another way to load the best settings; 20 trials shared by a whole rung; folds for every version or for none; full runs only for winners; a GPU with more memory | Accepted 2026-12-01 by the team lead |
| Decision 22 | **Helmet look and one-scan connect** (replaces the frosted-glass, visionOS-style cards): the headset view looks like a camera operator's monitor inside a helmet. Pink outline only on the wearer's own things, with name, score and "ours" or "pretrained"; amber dashed lines for "not sure"; thin white corner brackets with the kind on everyday objects the detector finds (pretrained, never a name, no sighting); a dark glass status strip; Barlow Semi Condensed type. Decision 15's stereo rules stay. Setup is one scan: the laptop's main page (only on the laptop itself) shows a QR code with the pairing code inside the link's `#` part, so it never appears in a web address the brain receives or logs; the phone pairs by itself and opens the headset view; the laptop shows "phone connected", then mission control. The stills are kept outside git | After testing on the iPhone, the view felt empty (only taught kinds were shown) and connecting needed a code from the terminal and two links. The team lead wants "mission control inside a superhero's helmet": everything at once, original (no film names, logos or screens), the wearer's own things singled out, setup in one scan. Not chosen: radar data blocks (looks like every film HUD), airport-sign bands (clear but no helmet feeling), the usual glowing-cyan rings | Accepted 2026-12-03 by the team lead (changes `mine-find-objects`, `security-pairing-code`, `screen-stereo-view`, `easy-readable-cards`; adds `screen-connect-page`) |
| Decision 23 | **What "forget" deletes**. Forgetting a person deletes their fingerprints, sightings, reminders and up-close events, plus every saved picture where the app recognised them and any other file it saved about them. They may still be visible in pictures where the app did not recognise them. Snapshots are deleted at the first brain start after 7 days. Teaching close-ups are kept until their item is forgotten. The app says this before deleting and in its report. A test proves that nothing else about them remains. Forgetting an item deletes its record, fingerprints, close-ups, sightings and their snapshots, reminders and up-close events. Other pictures may still show it. The name may stay inside other names and reminder text. "Forget everything" deletes all memory, and the page asks twice. The database changes are saved together or not at all, then the files are deleted. Any files left are never shown, and are tried again at each start | Recorded names cannot find a person who was visible but not recognised. Deleting every saved picture would lose all "last seen" pictures, and some items would need teaching again. This is a local course project tested with friends. Not chosen: deleting every saved picture whenever a person is forgotten | Accepted 2026-12-01. **The team lead chose the rule and wording for people.** Claude, coordinating the work, made the other choices after the team lead asked for fewer policies. No teammate reviewed this |
| Decision 24 | **Training for moved items** (replaces the Zen Lookalikes recordings), decided before any rung 6 score: (1) a **moved-item check**: teach an item from one CORe50 session (place) and find it in another; (2) rungs 6, 7 and 8 pick their winner by the **average** of SOP validation Recall@1 and moved-item Recall@1; (3) **CORe50** replaces Zen Lookalikes for the check and rung 8. Its sessions 3, 7 and 10 are the test set, used once. One of the other 8 sessions, drawn with seed 0 before any score, is the check session, and rung 8 trains on the remaining 7 (one of which, also drawn with seed 0, is the teaching session); (4) **PODS** is a final test only: its 70 test objects, scored once per rung's final model; (5) rung 6 adds **weight blending** (WiSE-FT): the winner's backbone mixed with the original DINOv3 at 0.25, 0.5 and 0.75, keeping the winner's head, chosen by rule 2, with no extra training; (6) rung 7 adds a **background swap** (SOP's white backgrounds replaced by room photos from ARKitScenes and Hypersim, after removing every photo with a person or a face) and **lamp colour casts**, as one version; (7) the headset clips stay, small and test only; (8) the app's teaching and cutoff are improved in a separate task. (9) SageMaker may also run rungs 7 and 8 (adds to Decision 11), with only SOP's training and validation pictures, CORe50's 7 training sessions and its check session, and the filtered backgrounds in private storage; never CORe50's test sessions, PODS or headset clips. Each dataset download, upload and paid job still needs its own yes, and rung 6 needs its own spending limit | The app finds a taught item well in the same place, but worse after it moves. SOP is mostly product photos on white backgrounds, and in an informal live check on 2 December the frozen DINOv3 named a taught bottle more often than our fine-tuned model. Research supports each change: fine-tuning on narrow data loses robustness and blending weights restores much of it ([Wortsman et al. 2022](https://arxiv.org/abs/2109.01903), [Kumar et al. 2022](https://arxiv.org/abs/2202.10054)); swapping backgrounds reduces background bias in metric learning, tested on SOP ([Kobs and Hotho 2022](https://arxiv.org/abs/2210.01615)); realistic colour casts fool networks that plain colour jitter does not prepare ([Afifi and Brown 2019](https://arxiv.org/abs/1912.06960)). CORe50 films 5 lookalikes per kind in 11 places, which is the moved-item problem, without recording our own. Not chosen: recording Zen Lookalikes; an extra rung 7 run without the swap; head-first fine-tuning (LP-FT) versions, which cost more AWS runs; generating new pictures with an image model | Accepted 2026-12-06 by the team lead (changes `train-ladder`, `train-evaluate`, `data-no-leaks`; replaces `data-record-lookalikes` with `data-public-sets` and `data-headset-clips`). The project no longer releases a dataset of its own, and the report says so |

**Decision 19:** question 1 is still open (the team lead decides; nothing may assume an answer). Question 2 is answered:
1. **Before task 308 (voice assistant):** Decision 13 sends the snapshots that match a memory question to the cloud language model. These can now show strangers. Are they still sent as they are? No code sends snapshots yet.
2. **Before task 306 (forget): answered by [Decision 22](#decisions).** A forgotten person may still be visible in pictures where the app did not recognise them, including teaching close-ups.

**Decision 13 rules** (the cloud gate):
1. These may leave the laptop, each only when the wearer speaks or asks: the command audio (to cloud speech-to-text), the command text (to the cloud language model), one picture per explicit "ask" (to the cloud vision model), and the sightings and snapshots that match a memory question (to the cloud language model). The live stream never leaves the laptop.
2. Pictures are sent as they are (faces are not blurred), shrunk to at most 1024 px with metadata removed.
3. At most one ask every 3 seconds; never a stream.
4. The cloud vision model gets no tools; its answer is only shown and spoken.
5. Timeouts: 5 seconds for the language model (then the simple rules), 8 seconds for an ask, 5 seconds for speech-to-text (then faster-whisper on the laptop).
6. One setting, `cloud_enabled`, turns all cloud use off; everything else keeps working (faster-whisper, the simple rules, local memory answers).
7. The API key lives in `ZEN_CLOUD_API_KEY` (environment or a git-ignored `.env`), never in code.
8. Free tiers are allowed. Tests use fake providers and never call a real model. The team lead first chose Groq on 3 December 2026 after comparing both providers.

**11 December 2026.** The team lead chose Groq Whisper for cloud speech-to-text, with the laptop as backup. Cloud command picking and memory answers try Groq, then Gemini, then the word rules or local answers. Vision tries Gemini, then Groq with the same picture. Gemini uses `GEMINI_API_KEY` from the environment or a git-ignored `.env`. The team lead accepted Gemini's free-tier terms for the demo. Google may use requests and answers to improve its products. [Cloud provider terms review](quick-tests/cloud-provider.md#part-1-terms-and-limits-no-requests-sent)

