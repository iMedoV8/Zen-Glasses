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
| Public data and preparing it | 20% | A big public dataset (Stanford Online Products), plus public objects filmed in many places (CORe50, PODS) for the moved-item check; we no longer publish a dataset of our own ([Decision 24](design.md#decisions)) |
| Building and tuning models | 40% | The **training ladder**: 9 rungs, each adds one training technique and measures what it adds |
| Evaluating the results | 20% | Scores with error ranges on four test sets, plus live trials of every feature |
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
| **Did I do it today?** *(later)* | "Did I take my medicine?" → "Seen held up close at 08:14" | Rule: the item was held close to the camera for 2 seconds or more. Later (dropped for the talk on 11 Dec 2026 by the team lead) |
| **Forget** | "Forget Omar" → his saved data and the pictures where he was recognised are deleted | The memory database |
| **Video search** *(later)* | Upload a walk-through video and ask where something was | Our model on the video. Off by default; later (dropped for the talk on 11 Dec 2026 by the team lead) |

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
| 6 | Fine-tuning styles, including LoRA, then blending | Train a little, the whole model, or small add-on layers; keep the best, then mix it with the original model so it stays robust |
| 7 | Head-camera augmentation | Add fake blur, low light, tilt, room backgrounds and lamp colours so it copes with a moving head and a moved item |
| 8 | Second stage on CORe50 | Finish training on public objects filmed in many places |

Each rung's settings are tuned with Optuna on validation data, checked across 3 data folds, and the final setting is trained with 3 seeds.

## 5. Data and evaluation (the 20% + 20%)

| Dataset | Used for |
|---|---|
| Stanford Online Products (public) | Training and testing on unseen products |
| **CORe50** (public: 50 objects, 5 lookalikes per kind, 11 places) | The moved-item check (teach in one place, find in another), the last training rung, and a test on new places ([Decision 24](design.md#decisions)) |
| PODS (public: 100 household objects) | A final test with clutter and new poses |
| Headset clips (ours) | Testing on footage filmed through the glasses |
| Voice commands (ours, about 50 sentences) | Testing the voice assistant |

We cut videos into pictures, crop out each object, drop blurry crops and near-duplicates, and split the data so nothing leaks between training and testing (our recordings are split by recording session, never by frame).

We measure **Recall@1** (how often the right item comes first), Recall@5 and MAP@R for every rung on four test sets (SOP, CORe50's test places, PODS, headset clips), with 95% confidence intervals, plus the moved-item check; plus live trials of every feature (for example, 40 tries of "which one is mine?"). The test data is used once, for the final numbers; all tuning uses validation data.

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
| Cloud | Cloud speech-to-text, language model and vision model, free tiers | Used only on request. The team lead chose Groq. |
| Laptop app | FastAPI, WebSockets, SQLite | A web server; a live connection to the phone; a small database file |
| Pages | Plain HTML, CSS and JavaScript served by the brain; Streamlit for experiments | The pages need no build step; the iPhone opens the headset page as a Home Screen web app; Streamlit is a quick app for trying experiments |
| Quality | ruff, pytest, gitleaks, GitHub Actions | Style checks, tests, a secret scanner, automatic checks on every pull request |

The team lead chose **Groq** on 3 December 2026 (quick test "Cloud provider"). The backbone is DINOv3-small ([Decision 2](design.md#decisions)); quick test "Backbone" still compares it with DINOv2-small. Training runs in Kaggle or Colab notebooks or on the Legion laptop. Amazon SageMaker (paid) runs the rung 4 check and rungs 5 and 6; the rung 4 check and rung 5's five searches have run there ([Decision 11](design.md#decisions); [plan](../specs/119-sagemaker-training/plan.md)).

## Starting the brain

1. Install mkcert with `brew install mkcert` on macOS or `choco install mkcert` on Windows.
2. From the repository root, run `mkcert -install` and create a `certs/` folder.
3. Run this command with your laptop's local network address in place of `<laptop-ip>`. On a Mac that will use an iPhone hotspot, also include the Mac's local name from `scutil --get LocalHostName` with `.local` appended.

   ```sh
   mkcert -cert-file certs/brain.pem -key-file certs/brain-key.pem <laptop-ip> localhost 127.0.0.1
   ```

4. Run `make brain` and open `https://<laptop-ip>:8443/api/health`.
5. To pair, open `https://localhost:8443` on the laptop and scan its QR code with the phone: the phone pairs by itself and opens the headset view. Or open `https://<laptop-ip>:8443/pair` on the phone, type the six-digit code shown on the laptop (it is also in the terminal) and press **Pair**. If the address has an allowed `next` page (`/headset/`, `/audience/` or `/memory/`), the browser goes there; otherwise it opens the headset view. A phone must trust the certificate first ([steps 4 and 5 of Phase 4.1](implementation-plan.md#phase-41-quick-test-phone-streaming-and-a-rough-headset-no-code)). After 5 wrong codes in a row, wait 60 seconds and use the new code from the terminal. Restarting the brain ends every pairing, so pair again with its new code. Without a browser, send `{"code":"123456"}` (with your code) to `POST /api/pair`.
6. For the headset page, open `https://<laptop-ip>:8443/headset/` in Safari on the iPhone and choose *Share → Add to Home Screen*. Open it from the new icon, pair again if it asks, and press **Start** before putting the phone in the box. To test it in your hand or with a laptop webcam, open `/headset/?mono=1`. **Do not use reminders with this page yet.** The brain marks them as sent, but the page cannot show them until task 404. This page has not been tested on a real iPhone yet.

### Start in one click

After `make setup` and the mkcert steps above, double-click **Start Zen Glasses.command** in Finder.
Or run `uv run python scripts/start.py` from the repository root. When the laptop page opens,
scan its QR code with your iPhone on the same Wi-Fi. Press Ctrl+C in the terminal to stop.

To let the Mac join a saved iPhone hotspot when it has no local network address, add a file
named `.env.hotspot` in the project folder with `ZEN_HOTSPOT_SSID="Your iPhone hotspot name"`.
Use the name shown in the Mac's Wi-Fi menu. macOS handles the password. If the Mac changes
addresses, the QR code uses its local name when the certificate covers that name. For manual
pairing, open the phone link the terminal prints and type the code on the laptop page.

- `--fake` uses example detections without loading models.
- `--check` runs `make check`.
- `--no-browser` prints the laptop address so you can open it yourself.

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
  To download our published trained package ([`iMedoV8/Zen`](https://huggingface.co/iMedoV8/Zen),
  **Built with DINOv3**, under Meta's DINOv3 licence) with SHA-256 verification, run `make download-model`
  (or `uvx --from huggingface_hub hf download iMedoV8/Zen --local-dir artifacts/zen-ft`).

To make the untrained package, finish rung 1 and run
`uv run python -m zen_glasses.export --config configs/rung1.yaml`.

For page work without weights or packages, run `ZEN_DETECTIONS=fake make brain`. `/api/health` shows
`"detections": "fake"`.

### Teach an item

1. Start the brain in real mode, pair and connect a headset that sends pictures.
2. Send `{"name":"My charger","type":"item"}` to `POST /api/enrolments` with the pairing token.
   Add `"kind":"phone charger"` to tell the detector what to look for. If you have a track ID
   from the latest picture, add `track_id` to pick that box.
3. Keep the same item on the centre dot and turn it slowly. Keep lookalikes away. The brain
   needs 10 large, sharp close-ups from different views. It waits while the item is out of
   view, shows a hint when a picture is skipped, and gives up after 30 seconds without a new
   close-up or 3 minutes in total. Say "cancel teaching" to stop.
4. Check `GET /api/enrolments/{id}` with the same token. Once it says `learned`, the name appears
   on the third matching picture in a row. Use `"add_to_existing":true` to add more examples.
5. When the item moves somewhere new and is found less well, teach it again there: say "this is
   my charger" and answer "yes". The new close-ups are added to the old ones, up to 50 (5 teachings).

**Setting the live cutoff from camera pictures.** The package's cutoff was chosen on catalogue
photos. To choose one from your own camera, record labelled close-ups and run
`python -m zen_glasses.evaluate.camera_cutoff` with `--write`; the package keeps its own number as
`package_threshold`, and `--reset` puts it back. The steps are in
[the task 315 quickstart](../specs/315-moved-item-app-fixes/quickstart.md).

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

Rung 6 compares how much of DINOv3 to fine-tune: the last 2 blocks, all of it, or LoRA with rank 4, 8 or 16, each with and without layer-wise learning-rate decay ([rung 6 configs](../configs/rung6/), ten variants). Every run records how many weights it trained (`trainable_params` in `metadata.json`) and how long it took (`epoch_seconds` in `log.csv`, `train_seconds` in `metadata.json`). All ten files use the rung 5 winner's loss (triplet with its tuned margin) and 10 search trials each.

Rung 7 adds head-camera augmentation (motion blur, low light, tilt, crop, JPEG, noise; [rung 7 config](../configs/rung7.yaml)) and, from [Decision 24](design.md#decisions), room backgrounds and lamp colours. It scores the CORe50 moved-item check next to SOP validation and chooses settings by their mean. Rung 8 ([config](../configs/rung8.yaml)) continues from rung 7's model on CORe50's 7 training sessions. The steps from download to rung 8, in order, are in [task 130's quickstart](../specs/130-rung78-moved-item-code/quickstart.md). To see what the changed pictures look like, save a grid of one SOP photo: `uv run python -m zen_glasses.train.augment_grid --config configs/rung7.yaml --image <a photo inside datasets/sop> --out results/augmentation_grid.png` (add `--only-new` to see only the background swap and lamp colours).

Rung 8 adapts the model to objects seen in many places: it starts from rung 7's best checkpoint (`init_from` in the [rung 8 config](../configs/rung8.yaml)), trains on CORe50's 7 training sessions with lower learning rates, is tuned on the moved-item check, and scores SOP validation before and after to show any forgetting (`extra_val_before` and `extra_val_after` in `scores.json`). It has no leave-one-session-out and no product folds; no picture from CORe50's test sessions 3, 7 and 10 is opened (the run record keeps only a fingerprint of the test list's text, as for SOP).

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
- [`notebooks/train_rung.ipynb`](../notebooks/train_rung.ipynb) trains one rung. Set `COMMIT` and `CONFIG` (and `MODE` for a settings search) in its first cell. It needs a read-only GitHub token saved as the notebook secret `GITHUB_TOKEN` and SOP: on Kaggle as an attached private dataset, on Colab in Google Drive. It writes `run-<run_name>.zip`; unzip it into `runs/` on your laptop.

Only SOP's training and validation pictures (and later CORe50's training and check sessions and the filtered backgrounds) go to a notebook, never SOP's test pictures, CORe50's test sessions, PODS, faces, voices or headset clips. Do not run `uv sync` in a notebook: on Linux it installs the CPU-only PyTorch that CI uses, and the run would ignore the GPU. The notebook installs our package on top of its own GPU PyTorch instead.

For a code-by-code learning walkthrough, start with [`study/training-notebooks/00_start_here.ipynb`](../study/training-notebooks/00_start_here.ipynb), then read notebooks 01–12 in order. These explain the training code; they are separate from the Kaggle and Colab run notebooks above.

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

### Training on Amazon SageMaker (paid)

> **In short.** Build the packages, read the plan and its highest cost, approve that exact plan, then start it. **Nothing is sent to AWS without `--start`. Uploads and new jobs also need a one-time approval.** AWS charges your account, and credits are not a spending limit. [Decision 11](design.md#decisions) allows SageMaker for rungs 5 and 6 and the rung 4 check, and [Decision 24](design.md#decisions) adds rungs 7 and 8. **It does not approve any spending.** Rules: [`specs/119-sagemaker-training`](../specs/119-sagemaker-training/spec.md).

**Not tested on real AWS yet.** It has been tested with the real AWS command-line tool and a fake server. The paid test comes first. It checks the software image, GPU memory, speed and bf16, but makes no score.

Use a Mac or Linux computer. Run every command from the repository's main folder, at a commit that is on GitHub's `main`, with no changed tracked files.

**1. Set up once, in the AWS website (the team lead).** The launcher never does these steps.

- Check the credits: how much is left, when they expire, and **whether they cover SageMaker**. Check the latest bill, and add billing alerts. Alerts arrive late, so they are **not** a spending limit.
- **SOP's pictures may go only in private S3 storage, and must never be shared publicly.** On 2026-11-30 the team lead decided not to check SOP's terms for this storage, because this is a local course project. Nobody has confirmed that the terms allow it. Each upload still needs its own approval.
- Make one S3 bucket for this project in the chosen Region. Turn on all four "Block public access" settings and default encryption (SSE-S3). The launcher checks both.
- Make one IAM role that only the SageMaker service (`sagemaker.amazonaws.com`) can use. Give it only the permissions below, replacing `BUCKET`, the Region and `zen` (the prefix). This follows [AWS's example for training jobs](https://docs.aws.amazon.com/sagemaker/latest/dg/sagemaker-roles.html), with tighter S3 access: the job can only read the packages, can write only in the `jobs` folder, and cannot delete anything.

```json
{
  "Version": "2012-10-17",
  "Statement": [
    {"Effect": "Allow", "Action": ["cloudwatch:PutMetricData", "logs:CreateLogStream", "logs:PutLogEvents", "logs:CreateLogGroup", "logs:DescribeLogStreams", "ecr:GetAuthorizationToken"], "Resource": "*"},
    {"Effect": "Allow", "Action": ["s3:ListBucket"], "Resource": "arn:aws:s3:::BUCKET"},
    {"Effect": "Allow", "Action": ["s3:GetObject"], "Resource": ["arn:aws:s3:::BUCKET/zen/packages/*", "arn:aws:s3:::BUCKET/zen/jobs/*"]},
    {"Effect": "Allow", "Action": ["s3:PutObject"], "Resource": "arn:aws:s3:::BUCKET/zen/jobs/*"},
    {"Effect": "Allow", "Action": ["ecr:BatchCheckLayerAvailability", "ecr:GetDownloadUrlForLayer", "ecr:BatchGetImage"], "Resource": "arn:aws:ecr:us-east-1:763104351884:repository/pytorch-training"}
  ]
}
```

**2. Make the private settings file.** Settings, plans, approvals and start records stay in `~/.zen-glasses/sagemaker/`, outside git. Only your user may open this folder and its files (`chmod 700` for folders and `chmod 600` for files). Never copy the account number anywhere else. Put quotes around the account number and any amount that is not a whole number.

```yaml
# ~/.zen-glasses/sagemaker/settings.yaml
profile: zen-glasses
region: us-east-1
account_id: "YOUR 12-DIGIT ACCOUNT NUMBER"
sign_in: root
bucket: YOUR-BUCKET
prefix: zen
role_arn: "arn:aws:iam::YOUR 12-DIGIT ACCOUNT NUMBER:role/YOUR-ROLE"
total_limit_usd: "YOUR APPROVED TOTAL"
job_limits: {ml.g6.2xlarge: 1}   # no more than AWS's own limit
```

**3. Build the packages.** This makes no AWS calls. It prints both folders and their hashes, for use in the plans. OUT must be a new folder outside every git repository.

```bash
uv run --no-sync python -m zen_glasses.sagemaker.launch build --out OUT
```

**4. Write a plan and read it.** An `upload` plan has `name`, `kind`, `commit`, the four package values, `other_costs_usd` and `batch_limit_usd`. A `paid-test` or `training` plan also has everything after those in this example. Save it with the settings.

```yaml
name: first-test
kind: paid-test            # upload, paid-test or training
commit: FULL COMMIT SHA
code_folder: OUT/code      # use the full path
code_sha256: FROM BUILD
pictures_folder: OUT/pictures
pictures_sha256: FROM BUILD
other_costs_usd: "YOUR ESTIMATE"    # storage, requests, data transfer, logs and taxes
batch_limit_usd: "YOUR LIMIT FOR THIS BATCH"
weights_sha256: SHA-256 OF THE DINOv3 FILE OUR OTHER RUNS USED
image: 763104351884.dkr.ecr.us-east-1.amazonaws.com/pytorch-training@sha256:DIGEST
instance_type: ml.g6.2xlarge
volume_gb: 50
hours_per_job: "1"                  # AWS stops the job after this training time
price_per_hour_usd: "CURRENT AWS PRICE"
max_jobs: 1                         # includes jobs already running in the Region
jobs:
  - {name: gpu, config: configs/rung5/triplet.yaml, mode: paid-test}
```

```bash
uv run --no-sync python -m zen_glasses.sagemaker.launch plan PLAN.yaml
```

Read all of it. The highest cost is `jobs × hours × price + other costs`. **It is an estimate, not a bill.** For example, AWS may also charge for time before and after training. If anything changes, so does the plan's hash, and it needs a new approval.

**5. Approve this exact plan.** Only the team lead can approve a plan. After that, put its hash, price and batch limit in an approval file next to it. Write the price and limit exactly as the plan shows them. For an upload, the price is `"0"`.

```json
{"plan_sha256": "FROM THE PLAN", "price_per_hour_usd": "FROM THE PLAN", "limit_usd": "THE BATCH LIMIT"}
```

An approval works **once**. Once the launcher starts making changes, the approval stays used even if something fails, and its highest cost still counts toward the total. A new attempt needs a new batch name and approval. If every file in an upload is already in S3, nothing changes and no approval is used.

**6. Sign in, then upload or start.** Upload once for each pair of packages, then start the jobs.

```bash
aws login --profile zen-glasses
```

```bash
uv run --no-sync python -m zen_glasses.sagemaker.launch upload PLAN.yaml --start --approval APPROVAL.json
```

```bash
uv run --no-sync python -m zen_glasses.sagemaker.launch train PLAN.yaml --start --approval APPROVAL.json
```

The pictures take about 1.7 GB in 35 files. The launcher sends up to 4 picture archives at once and prints each file that finishes. **A speed test can look much faster than the real upload.** On 2026-11-30, sending one file at a time from our laptop to `us-east-1` managed only about 1.0 to 1.5 Mbit/s. At 1 Mbit/s, all the pictures take about 4 hours. Sending 4 at once should be faster, but it has not been measured on the real connection yet.

- **Keep the laptop's lid open** and plugged in until the launcher finishes. Closing the lid puts it to sleep and stops the upload. Do not run large downloads or other uploads.
- A sign-in lasts up to 12 hours, so run `aws login` again before a long upload.
- A connection can pause for up to 5 minutes. If a file fails, files already being sent may finish, but no new ones start. Then the launcher says why, if it can, and how many new files were uploaded. A new approval sends only the missing files.

The launcher never waits and starts jobs later: it refuses a batch that would go over a limit.

**7. Watch, stop and download.**

```bash
uv run --no-sync python -m zen_glasses.sagemaker.launch status --start
```

```bash
uv run --no-sync python -m zen_glasses.sagemaker.launch stop JOB --start --confirm JOB
```

```bash
uv run --no-sync python -m zen_glasses.sagemaker.launch download JOB --out RESULTS --start
```

- **A stopped or failed job cannot continue.** Files it already saved to S3 stay there, and AWS still charges for the time it used.
- Jobs keep running when the laptop is closed. If `stop` fails, **stop the job in the SageMaker website right away**.
- RESULTS must be outside git. Every listed file's size and hash are checked, and existing results are never replaced. If a check fails, the files that were downloaded go in a folder ending in `.unverified-1` (or the next free number). **Do not use them as results.** Failed and stopped jobs are downloaded too, and are still reported.
- Then [evaluate each main run](#evaluate-a-saved-run) on validation, with `--data-dir datasets/sop`, because the run recorded the job's own data folder. Never use `--final` for this check.

**If the launcher says "check this one"**, AWS did not confirm whether the job started. Run `status --start`, and look at the training jobs in the SageMaker website. If the job is there, stop it or let it finish. If it is not there after several minutes, the launcher still refuses new jobs, to be safe. The team lead can then change `"pending"` to `"failed"` in that job's file in `~/.zen-glasses/sagemaker/jobs/`. Its cost still counts toward the total.

**8. Finish.** Check AWS's bill before each new batch, and report the real cost. For rung 5, the team lead checks it before each of the three approval groups instead ([task 125](../specs/125-rung5-tuned-configs/spec.md)). The launcher never deletes anything, and **S3 keeps charging for stored files**. The team lead deletes them in the AWS website, but only after the downloads are checked and backed up. Then sign out:

```bash
aws logout --profile zen-glasses
```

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

- **Privacy:** only people you named are recognised; strangers stay "unknown" (they may appear in the background of a saved snapshot, [Decision 19](design.md#decisions), or of an item's teaching close-up, [Decision 20](design.md#decisions)); "forget" deletes what [Decision 22](design.md#decisions) lists and says what may remain; the cloud gets command audio and text, one picture per ask and matching memory records, only when you speak or ask; the live stream never leaves the laptop; the API key (the password for the cloud service) lives in a `.env` file, never in git; no face, voice, recording or dataset is ever put in git.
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
