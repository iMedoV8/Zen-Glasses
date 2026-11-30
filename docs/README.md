# Zen Glasses: start here

> **In short.** Smart glasses made from a phone in a VR box. You can ask them anything about what you see, and unlike other smart glasses they know **your** things: which bottle is yours, where you left your keys, what you wanted to remember. The part that recognises your things is a model **we train ourselves**, and that training is what the course grades most.
>
> Read this page first, then your section of the [build plan](implementation-plan.md).

## 1. The documents

There are only a few. Each starts with an "In short" box.

| Document | Read it for |
|---|---|
| **This page** | The whole project in a few minutes |
| [Build plan](implementation-plan.md) | **What you do, in order**: three roles, each with phases and checklists, from installing the tools to the final demo |
| [Design](design.md) | The approved design and the list of decisions |
| [Requirements](requirements.md) | Exactly what each feature must do, with tags like `ask-one-picture` |
| [Training and data](training-and-data.md) | The training ladder, the datasets, recording and consent, how we measure |
| [System](system.md) | How the brain and pages are built: folders, requests, live messages, database, screens, privacy measures |
| [Demo and report](demo-and-report.md) | The demo script, the 15 demo checks, rehearsals, the report chapters |
| [Proposal](proposal.md) | The course proposal (handed in; kept as it was) |
| [Rules](../RULES.md) and [AGENTS.md](../AGENTS.md) | The rules for working in this repository |

Older, longer versions of these documents are in [`archive/`](archive/README.md). They are not kept up to date; when they differ, the documents above win.

## 2. Why this project scores well

The course (CS366 Introduction to AI) grades five things:

| What is graded | Weight | How we cover it |
|---|---|---|
| Choosing a real problem | 10% | People lose things and mix up identical items; we show a live demo |
| Public data and preparing it | 20% | A big public dataset (Stanford Online Products), plus our own dataset that we publish |
| Building and tuning models | 40% | The **training ladder**: 9 rungs, each adds one training technique and measures what it adds |
| Evaluating the results | 20% | Scores with error ranges on three test sets, plus live trials of every feature |
| The report | 10% | Chapters that follow these five points |

The instructor cares most about **training and training techniques**, so the training ladder is never cut.

## 3. What the glasses do

| Feature | Example | What does the work |
|---|---|---|
| **Which one is mine?** | Four identical bottles; only yours gets a label. A switch shows the same scene with an untrained model, so you see what training adds | **Our trained model** |
| **Where did I leave it?** | "Where are my keys?" → "Last seen on the shelf at 14:28" + a photo | A log of what the glasses saw, using our model |
| **Teach a new item** | "This is my charger" → recognised after about 10 pictures, no retraining | Our model |
| **Item reminders** | Look at your bag → "Pack the charger" pops up and is read aloud | Our model + saved reminders |
| **People** | Learn a person's face when you name them, "who did I see today?", reminders about people | Ready-made face models (not trained by us) |
| **Voice assistant** | "Remind me to ask Omar about the deadline" | A cloud service turns speech into text (the laptop does it when offline); a cloud AI picks the command; simple rules are the backup. Typing always works |
| **Ask about what I see** | "What is this?", "Read this sign", "Translate this menu" | A cloud AI that understands pictures. One picture per question |
| **Did I do it today?** | "Did I take my medicine?" → "Seen held up close at 08:14" | Rule: the item was held close to the camera for 2 seconds or more |
| **Forget** | "Forget Omar" → every trace deleted | The memory database |
| **Video search** | Upload a walk-through video and ask where something was | Our model on the video |

**Cut:** hand tracking (too fragile, and not about training).

## 4. The training ladder (the 40%)

A sequence of training experiments. Each step (a **rung**) keeps the best setup so far and adds one technique; then we measure whether it helped. That way the report can say exactly what each technique is worth. We train on **Stanford Online Products** (SOP): 120,000 photos of 22,600 products; the products used for testing never appear in training. Full details: [training and data](training-and-data.md#2-the-training-ladder).

| Rung | What it adds | In plain words |
|---|---|---|
| 0 | ResNet-18 trained from scratch with triplet loss | A model that starts knowing nothing. Shows how much a pretrained start helps |
| 1 | Frozen DINOv3-small + nearest neighbour | A strong ready-made model used as-is: compare fingerprints, pick the closest |
| 2 | Frozen features + logistic regression | The same model with a simple classifier on top |
| 3 | Fine-tune the last 2 blocks with triplet loss | Start training the ready-made model on our task |
| 4 | + batch-hard mining | Train mostly on the hardest lookalikes |
| 5 | Compare five losses | Try five ways of scoring "same vs different"; keep the best |
| 6 | Fine-tuning styles, including LoRA | Train a little, the whole model, or small add-on layers; keep the best |
| 7 | Head-camera augmentation | Add fake blur, low light and tilt so it copes with a moving head |
| 8 | Second stage on our own lookalike data | Finish training on our own recordings |

Each rung's settings are tuned with Optuna on validation data, checked across 3 data folds, and the final setting is trained with 3 seeds.

## 5. Data and evaluation (the 20% + 20%)

| Dataset | Used for |
|---|---|
| Stanford Online Products (public) | Training and testing on unseen products |
| **Zen Lookalikes** (ours, published with a [datasheet](datasheets/zen-lookalikes.md)) | The last training rung and a real-world test |
| Headset clips (ours) | Testing on footage filmed through the glasses |
| Voice commands (ours, about 50 sentences) | Testing the voice assistant |

We cut videos into pictures, crop out each object, drop blurry crops and near-duplicates, and split the data so nothing leaks between training and testing (our recordings are split by recording session, never by frame).

We measure **Recall@1** (how often the right item comes first), Recall@5 and MAP@R for every rung on three test sets, with 95% confidence intervals; plus live trials of every feature (for example, 40 tries of "which one is mine?"). The test data is used once, for the final numbers; all tuning uses validation data.

## 6. How the system works

```text
iPhone in VR box (/headset web app)        Laptop "brain" (the app on the laptop)
camera ── about 4 pictures a second ──▶    object detector finds things ─▶ our model says which one
                                           face models (only people you named)
labels, reminders, replies ◀────────────   memory database: sightings, reminders, people
spoken replies                                     │ only when you speak or ask:
                                                   ▼
                                           Cloud AI: command audio → speech to text
                                                     command text, memory records → language model
                                                     one picture → vision model

Projector (/audience page) ◀── what the wearer sees + scores, live log, trained/untrained switch
Laptop browser (/memory page) ◀── items, people, timeline, reminders, forget, video search
```

**What leaves the laptop**, only when you speak or ask: the command audio and text, one picture (not blurred) for "ask about what I see", and the sightings that match a memory question. The live camera stream, face fingerprints and the memory database never leave. Training runs in Kaggle or Colab notebooks; the trained model runs on the laptop. Without internet, everything we trained still works ([Decision 13 (cloud on request)](design.md#decisions), [Decision 11](design.md#decisions)).

## 7. Tools

| Part | Tools | What they are |
|---|---|---|
| Language | Python 3.12, `uv` | `uv` installs and runs Python and its libraries |
| Training | PyTorch, timm, DINOv3-small, Optuna | PyTorch trains models; timm gives ready-made ones; Optuna tunes settings |
| Seeing | YOLO-World, OpenCV YuNet + SFace | A ready-made object detector; ready-made face models |
| Voice | Cloud speech-to-text, faster-whisper, a cloud language model, simple rules | Speech to text in the cloud, with the laptop as the backup; the cloud AI picks commands; the rules are the backup |
| Cloud | Cloud speech-to-text, language model and vision model, free tiers | Used only on request; Gemini or Groq, chosen by a quick test |
| Laptop app | FastAPI, WebSockets, SQLite | A web server; a live connection to the phone; a small database file |
| Pages | Plain HTML, CSS and JavaScript served by the brain; Streamlit for experiments | The pages need no build step; the iPhone opens the headset page as a Home Screen web app; Streamlit is a quick app for trying experiments |
| Quality | ruff, pytest, gitleaks, GitHub Actions | Style checks, tests, a secret scanner, automatic checks on every pull request |

Still open: **which cloud company** (quick test "Cloud provider": Gemini or Groq). The backbone is DINOv3-small ([Decision 2](design.md#decisions)); quick test "Backbone" still compares it with DINOv2-small. Training runs in Kaggle or Colab notebooks or on the Legion laptop. Amazon SageMaker is approved for rungs 5 and 6, but no paid job has run ([Decision 11](design.md#decisions); [plan](../specs/119-sagemaker-training/plan.md)).

## Starting the brain

1. Install mkcert with `brew install mkcert` on macOS or `choco install mkcert` on Windows.
2. From the repository root, run `mkcert -install` and create a `certs/` folder.
3. Run this command with your laptop's local network address in place of `<laptop-ip>`.

   ```sh
   mkcert -cert-file certs/brain.pem -key-file certs/brain-key.pem <laptop-ip> localhost 127.0.0.1
   ```

4. Run `make brain` and open `https://<laptop-ip>:8000/api/health`.
5. To pair, send the six-digit code printed in the terminal to `POST /api/pair` as JSON, for example `{"code":"123456"}`.

Real detections use local files. The brain checks their checksums and never downloads them. `/api/health` shows
which models are ready, and the terminal says why one is not.

- Save the [official YOLO-World release weight](https://github.com/ultralytics/assets/releases/download/v8.4.0/yolov8s-worldv2.pt)
  at `weights/yolov8s-worldv2.pt` in this repository. YOLO-World is pretrained.
- Save the [official CLIP text model](https://openaipublic.azureedge.net/clip/models/40d365715913c9da98579312b702a82c18be219cc2a73407c4526f58eba950af/ViT-B-32.pt)
  as `clip/ViT-B-32.pt` inside Ultralytics' configured weights directory. The usual path is
  `weights/clip/ViT-B-32.pt` when starting from the repository root. Check `weights_dir` in Ultralytics'
  settings if you changed it.
- Keep each recognizer's manifest and weights together in `artifacts/zen-ft/` (trained by us) and
  `artifacts/dinov3-frozen/` (pretrained). If only the frozen package loads, it starts in the untrained slot.

To make the untrained package, finish rung 1 and run
`uv run python -m zen_glasses.export --config configs/rung1.yaml`.

For page work without weights or packages, run `ZEN_DETECTIONS=fake make brain`. `/api/health` shows
`"detections": "fake"`.

### Teach an item

1. Start the brain in real mode, pair and connect a headset that sends pictures.
2. Send `{"name":"My charger","type":"item"}` to `POST /api/enrolments` with the pairing token.
   Add `"kind":"phone charger"` to tell the detector what to look for. If you have a track ID
   from the latest picture, add `track_id` to pick that box.
3. Keep the same item in view and turn it slowly. Keep lookalikes away. The brain needs
   10 large, sharp close-ups within 10 seconds of the first processed picture.
4. Check `GET /api/enrolments/{id}` with the same token. Once it says `learned`, the name appears
   on the third matching picture in a row. Use `"add_to_existing":true` to add more examples.

The close-ups stay on the laptop so the brain can rebuild the fingerprints if the model changes.
See "Teaching requests" in [system §3.1](system.md#31-requests-rest).

### Add an item reminder

1. Start the brain in real mode and pair. Teach the item and copy its `entity_id`
   from the enrolment response once the status is `learned`.
2. Send `{"entity_id":3,"text":"Pack the charger"}` to `POST /api/reminders` with the
   pairing token as a bearer token. Replace `3` with your item's ID. Include `"repeat":true`
   if you want the reminder again after five minutes out of view.
3. Look at the item. The brain sends the reminder to your connected headset after at
   least one second of matches and at least three matching pictures. `GET /api/reminders`
   shows which reminders are still waiting.

See [system §3.1](system.md#31-requests-rest) for editing and deleting reminders.

## Run the pipeline

From the repository root, run `make setup` once. Then run `make smoke` to generate fake recordings, take centre crops, train a tiny model on CPU, and score it on validation. Smoke needs no downloaded model weights. Its scores only show that the pipeline runs.

After smoke, try rung 0 with `ZEN_DEVICE=cpu uv run python -m zen_glasses.train --config configs/fake_rung0.yaml`. Use `configs/rung0.yaml` for training from scratch once the SOP pictures and split files are ready.

After smoke, try rung 3 with `ZEN_DEVICE=cpu uv run python -m zen_glasses.train --config configs/fake_rung3.yaml`. Use `configs/rung3.yaml` to fine-tune pretrained DINOv3-small once the SOP pictures and split files are ready.

After smoke, try batch-hard mining with `ZEN_DEVICE=cpu uv run python -m zen_glasses.train --config configs/fake_rung4.yaml`. Use `configs/rung4.yaml` once the SOP pictures and split files are ready.

After smoke, search for settings on validation data. Then check the chosen settings across three groups of training products and across seeds 0, 1 and 2.

```sh
ZEN_DEVICE=cpu uv run python -m zen_glasses.train.search --config configs/fake_rung4.yaml --mode search
ZEN_DEVICE=cpu uv run python -m zen_glasses.train.search --config runs/fake_rung4-search/best_config.yaml --mode folds
ZEN_DEVICE=cpu uv run python -m zen_glasses.train.search --config runs/fake_rung4-search/best_config.yaml --mode seeds
```

Once SOP is ready, compare the five rung 5 losses by running the search for each [rung 5 config](../configs/rung5/). Each gets the same search budget and saves its own `trials.csv`.

Rung 6 compares how much of DINOv3 to fine-tune: the last 2 blocks, all of it, or LoRA with rank 4, 8 or 16, each with and without layer-wise learning-rate decay ([rung 6 configs](../configs/rung6/), ten variants). Every run records how many weights it trained (`trainable_params` in `metadata.json`) and how long it took (`epoch_seconds` in `log.csv`, `train_seconds` in `metadata.json`). Before the real runs, set the loss block in all ten files to the rung 5 winner.

Rung 7 adds head-camera augmentation (motion blur, low light, tilt, crop, JPEG, noise; [rung 7 config](../configs/rung7.yaml)) and scores our session s3 next to SOP validation, choosing settings by their mean. To see what the changed pictures look like, save a grid of one object crop: `uv run python -m zen_glasses.train.augment_grid --config configs/rung7.yaml --image <a crop inside datasets/zen_lookalikes> --out results/augmentation_grid.png`.

Rung 8 adapts the model to our own items: it starts from rung 7's best checkpoint (`init_from` in the [rung 8 config](../configs/rung8.yaml)), trains on our sessions s1 and s2 with lower learning rates, and scores SOP validation before and after to show any forgetting (`extra_val_before` and `extra_val_after` in `scores.json`). Compare settings with leave-one-session-out over s1, s2 and s3: `uv run python -m zen_glasses.train.search --config configs/rung8.yaml --mode loso`. Session s4 is never read.

The finished model goes to the brain as a package with a "sure enough to say a name" threshold, chosen on validation so that at least 95% of the names said are right: `uv run python -m zen_glasses.export --config configs/rung8.yaml --name zen-ft --baseline runs/rung1`. It writes `artifacts/zen-ft/` (weights, `manifest.json` with `trained_by: "us"`, `gallery.npz` of our items, and `threshold_table.csv` with precision and coverage at each threshold). Export refuses a model whose validation Recall@1 is below rung 1's on the same split.

To watch training work, run `uv run python -m zen_glasses.train.animation --config <config>` (add `--group bottles` for one lookalike group). It writes `watch_it_learn.gif`, `watch_it_learn.mp4` (when ffmpeg is installed), `watch_it_learn_figure.png` (before and after, for the report) and `separation.csv` (how similar pictures of the same item are versus different items, per epoch) in the run folder. The lab app's "Watch it learn" tab shows them.

After smoke, run rung 1 (frozen nearest neighbour) and rung 2 (linear probe) on the fake crops. Each writes validation scores to `scores.json` in its run folder. You can also try exporting the frozen stand-in from the rung 1 run, but expect a refusal: the random-weight stand-in never reaches the 95% precision the threshold needs, which is the rule working (with real DINOv3-small on SOP it should be reached).

```sh
ZEN_DEVICE=cpu uv run python -m zen_glasses.train --config configs/fake_rung1.yaml
ZEN_DEVICE=cpu uv run python -m zen_glasses.train --config configs/fake_rung2.yaml
uv run python -m zen_glasses.export --config configs/fake_rung1.yaml --out artifacts/stand-in-frozen
```

Once `datasets/sop/` has the SOP pictures and `splits/sop_v1/` has `train.txt` and `val.txt`, run the SOP configs. After rung 1 finishes, export its pretrained DINOv3-small backbone. The export writes `model.safetensors` and `manifest.json` to `artifacts/dinov3-frozen/`.

```sh
uv run python -m zen_glasses.train --config configs/rung1.yaml
uv run python -m zen_glasses.train --config configs/rung2.yaml
uv run python -m zen_glasses.export --config configs/rung1.yaml
```

### Getting SOP and its split files

Run this once on the laptop (about 3.1 GB from Stanford's official FTP server; it needs internet and about 6 GB of free space while unpacking):

```sh
uv run python -m zen_glasses.data.sop --config configs/data_sop.yaml
```

The very first time, `configs/data_sop.yaml` has no sha256 yet: the command prints the download's sha256 and stops without unpacking. Write it into the config (or, for that first download only, rerun with `--trust-first-download`). After that it checks the download's size and sha256 against the config, refuses a zip that would unpack to more than twice its size, unpacks it safely into `datasets/sop/` (ignored by git), keeps SOP's official train and test split, takes 10% of the training products as validation (seed 0), and writes `splits/sop_v1/train.txt`, `val.txt` and `test.txt`. The split files are committed, so everyone uses the same split. `sop_v1` is frozen: a different split must be saved as `sop_v2`. Add `--keep-zip` to keep the zip (for uploading SOP to Kaggle or Google Drive).

### Training in a notebook (Kaggle or Colab)

The real rungs run in a free GPU notebook ([Decision 11](design.md#decisions)). Upload one of these to Kaggle or open it in Colab, switch the GPU on, and run all cells:

- [`notebooks/timing.ipynb`](../notebooks/timing.ipynb) times one training step on the notebook's GPU. It needs no data (random pixels) and no clone of our repository. Paste its table into [quick test "Training time"](quick-tests/training-time.md).
- [`notebooks/train_rung.ipynb`](../notebooks/train_rung.ipynb) trains one rung. Set `COMMIT` and `CONFIG` (and `MODE` for a settings search) in its first cell. It needs a read-only GitHub token saved as the notebook secret `GITHUB_TOKEN` (our repository is private) and SOP: on Kaggle as an attached private dataset, on Colab in Google Drive. It writes `run-<run_name>.zip`; unzip it into `runs/` on your laptop.

Only SOP (and later Zen Lookalikes) goes to a notebook, never faces, voices or headset clips. Do not run `uv sync` in a notebook: on Linux it installs the CPU-only PyTorch that CI uses, and the run would ignore the GPU. The notebook installs our package on top of its own GPU PyTorch instead.

### Training on the Legion laptop (NVIDIA GPU)

The team lead's Legion laptop (6 GB of GPU memory, 32 GB of memory) can run the rungs that train the last 2 blocks, and rung 0. Rung 6's full and LoRA variants may not fit in 6 GB; run those in a notebook rather than shrinking the batch, so the rungs stay comparable.

1. Update the NVIDIA driver, then run `make setup` (or `uv sync`) once.
2. Replace the CPU-only PyTorch with the CUDA build (Windows or Linux; torch 2.15.0 has `cu132` and `cu134` builds):

   ```sh
   uv pip install --reinstall torch torchvision --index-url https://download.pytorch.org/whl/cu132
   uv run --no-sync python -c "import torch; print(torch.cuda.is_available(), torch.cuda.get_device_name())"
   ```

3. Train with `uv run --no-sync` so uv does not put the CPU build back: `uv run --no-sync python -m zen_glasses.train --config configs/rung3.yaml`. The run's `metadata.json` should say `cuda`. Run `uv sync` again before `make check`.

RTX 30 and 40 series GPUs support bf16 natively, so the configs' `mixed_precision: bf16` is used there. On GPUs without native bf16 (such as the T4 and P100), a run trains in full precision and records `"precision_used": "float32"` in `metadata.json`. When a run uses bf16, it records `"precision_used": "bf16"`.

The [task 101 data model](../specs/101-model-parts/data-model.md#config-configsyaml) shows how to write a training config. A wrong config stops the command at once, with a message naming the setting to fix.

To generate just the recordings and walk-through video, run `uv run python scripts/make_fake_data.py`. Use `--out DIR` to put the recordings in another folder. The video goes next to that folder.

After smoke, make the animation and open the lab app.

```sh
uv run python -m zen_glasses.train.animation --config configs/fake.yaml
uv run streamlit run app/app.py
```

Open [the lab app on the fake run](http://localhost:8501/?config=configs/fake.yaml). The animation and scores are saved in `runs/fake/`.

For real recordings, put one item per folder under `data/raw/<session>/<object_id>/`, using the sessions and item IDs in `configs/prototype.yaml`. Run the crop, train and evaluate steps in order.

```sh
uv run python -m zen_glasses.data.crop --config configs/prototype.yaml
uv run python -m zen_glasses.train --config configs/prototype.yaml
uv run python -m zen_glasses.evaluate --config configs/prototype.yaml
uv run python -m zen_glasses.perception.video_memory VIDEO OBJECT_ID --config configs/prototype.yaml
```

The crop command uses YOLO-World by default. Add `--no-detect` to take centre crops or `--min-conf F` to change the detection threshold from `0.05`. The video search command also uses the detector. Replace `VIDEO` and `OBJECT_ID` with a video path and an item ID. The prototype's `--config` evaluation command uses validation only.

### Evaluate a saved run

```sh
uv run python -m zen_glasses.evaluate --run runs/rung1 --split val
uv run python -m zen_glasses.evaluate --run runs/rung1-dinov2 --split val
uv run python -m zen_glasses.evaluate --run runs/rung1 --split val --against runs/rung1-dinov2
```

Use the names of your saved run folders. The toolkit rebuilds the model from the run record and checks that it reproduces the saved validation score. Use `--data-dir DIR` if the data is on a different path on your computer. It saves `scores.json` and `per_query.csv` under `runs/<run>/eval/<split>/` and updates `results/ladder_summary.csv`. With `--against`, the other run must already have saved scores on the same split and pictures. Read the product interval to decide whether the difference is clear. Fake data, stand-in models and random weights that nobody trained need an `--out DIR` outside `results/`. Rung 0 is a real run: we train it from random weights. The smoke run writes its summary to `runs/fake/eval/`.

For the final score, use one up-to-date copy of the repository for the whole team.

1. Choose the setting on validation. Write and commit the targets in `results/targets.md`. Make sure the working tree is clean, including untracked files.
2. Run `uv run python -m zen_glasses.evaluate --run runs/<run> --split test --final`. The toolkit checks Git, the targets and prior uses, then reproduces validation.
3. The toolkit appends and syncs the use in `results/test_set_uses.csv` before it opens or hashes the test split. A later failure still counts as a use. In that case, tell the team lead and keep the record.
4. Commit the updated use record and the results table before the next final score. On each test set, a rung gets one setting with seeds 0, 1 and 2, each used once. Rung 5 gets its 5 losses and rung 6 its 10 variants.
5. To compare two finished test results, use `--against` **without** `--final`. It reads both saved results and never opens the test set: `uv run python -m zen_glasses.evaluate --run runs/<run> --split test --against runs/<other>`.

### Score the live trials

```sh
uv run python -m zen_glasses.evaluate.trials new
uv run python -m zen_glasses.evaluate.trials score
```

1. `new` makes one blank sheet per trial in `trials/`, with every planned try already numbered ([training and data §9](training-and-data.md#9-live-trials)). It never changes a sheet that already exists. The numbers of tries are in `configs/trials.yaml`. Do not change them after a trial has started.
2. Fill in the sheets during the trials. Write `right`, `wrong` or `missed` (for `ask`: `right`, `wrong` or `refused`, from each of the two judges). For a stranger, `right` means they stayed "unknown", and `wrong` means the glasses gave them a name. Do not move, add or delete tries. Record failed tries too.
3. **Use codes such as `P1` or `V1`, never names.** Never write down what someone said, except for the prepared phrases. The sheets can say something about the people who took part, so git ignores `trials/`. Keep them on the team's private drive.
4. `score` checks every sheet before it saves anything. Then it saves only counts, scores and each sheet's sha256 (a fingerprint of the file) to `results/trials/summary.csv`. An unfinished sheet is marked `complete = no`.

Shares have a Wilson 95% interval, which treats the tries as independent. With the same few items or people, **the real uncertainty is larger**, and the report must say so. The voice command trial gets its own sheets and scorer in task 206.

## 8. Rules everyone follows

- **Privacy:** only people you named are recognised; strangers stay "unknown" (they may appear in the background of a saved snapshot, [Decision 19](design.md#decisions), or of an item's teaching close-up, [Decision 20](design.md#decisions)); "forget" deletes everything; the cloud gets command audio and text, one picture per ask and matching memory records, only when you speak or ask; the live stream never leaves the laptop; the API key (the password for the cloud service) lives in a `.env` file, never in git; no face, voice, recording or dataset is ever put in git.
- **Honest experiments:** fixed data splits; test data used once; every number can be reproduced (config file, seed, code version); always say what is pretrained and what we trained; report failures too.
- **A wrong name is worse than no name:** when unsure, the glasses say "not sure".
- **Write plain:** short sentences, names instead of codes, every new term explained.
- **How we build:** each task goes through spec-kit with Claude Code (spec → plan → tasks → build, tests first), one pull request per task, and `make check` and `make security` pass before pushing. Full rules: [RULES.md](../RULES.md).

## 9. Team and order of work

Three of us, each with their own sections of the [build plan](implementation-plan.md#1-who-does-what): the **team lead** (the training ladder and the brain, the laptop app), the **data worker** (data and evaluation), and the **screens worker** (screens, headset and demo).

Milestones, in order: proposal → data ready → training ladder done → evaluation done → report and demo. The [build plan](implementation-plan.md#2-order-of-work) splits the work into stages that are done in order, without dates.

## 10. Words

| Word | Meaning |
|---|---|
| **Brain** | The app on the laptop that does the recognising, remembering and answering |
| **Fingerprint (embedding)** | A list of numbers a model makes from a picture; pictures of the same thing get similar numbers |
| **Lookalike group** | 3–4 items that look almost the same, such as four steel bottles |
| **Rung** | One step of the training ladder |
| **Pretrained** | A model someone else already trained; we always say which parts are pretrained and which we trained |
| **Triplet loss** | Training on three pictures (an item, the same item again, a different item), pulling the matching pair together |
| **Fine-tuning** | Continuing to train a ready-made model on our own task |
| **Validation / test data** | Validation: held back to choose settings. Test: used once, for the final score |
| **Recall@1** | How often the right item comes out first |
| **Confidence interval** | The range the true score very likely sits in |
| **Threshold** | The minimum similarity needed to say a name; below it, "not sure" |
| **Sighting** | A record that something was seen: when, where, with a small snapshot |
| **Requirement tag** | A readable name for one requirement, such as `forget-delete-all`; tests are named after it |
| **Quick test** | A short throwaway experiment that checks an idea works before we build it |
| **Demo check** | One of the 15 checks that must pass before the demo is ready |
| **Spec-kit** | The step-by-step way we build each task with Claude Code |
| **Pull request** | A proposed change that a teammate reviews before it joins the main code |

More words are explained in the [build plan's basics](implementation-plan.md#4-basics-everyone-needs).
