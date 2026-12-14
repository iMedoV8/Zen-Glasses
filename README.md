<p align="center">
  <a href="https://zen-glasses-deck.vercel.app"><img src="docs/images/hero.jpg" alt="Zen Glasses: a headset with two glowing pink lenses. Glasses that remember what you see, and know your things." width="100%"></a>
</p>

<p align="center">
  <b>Nine bottles on a shelf. Any AI can say "bottle". These glasses know which one is yours.</b>
</p>

<p align="center">
  <a href="LICENSE"><img src="https://img.shields.io/badge/code-MIT-ff5ca8" alt="Code licence: MIT"></a>
  <a href="https://huggingface.co/iMedoV8/Zen"><img src="https://img.shields.io/badge/%F0%9F%A4%97%20model-iMedoV8%2FZen-ffd21e" alt="Trained model on Hugging Face: iMedoV8/Zen"></a>
  <a href="https://github.com/iMedoV8/Zen-Glasses/actions/workflows/checks.yml"><img src="https://github.com/iMedoV8/Zen-Glasses/actions/workflows/checks.yml/badge.svg?branch=main" alt="Status of the automatic checks"></a>
  <img src="https://img.shields.io/badge/python-3.12-7cc7ff" alt="Python 3.12">
</p>

<p align="center">
  <a href="https://zen-glasses-deck.vercel.app">Watch the presentation</a> ·
  <a href="#try-it">Try it</a> ·
  <a href="https://huggingface.co/iMedoV8/Zen">Trained model</a> ·
  <a href="#the-training-ladder">The training ladder</a> ·
  <a href="docs/README.md">Read the docs</a>
</p>

Zen Glasses turns an iPhone in a VR box into smart glasses that remember your things. Show them your bottle once, and they can pick it out from near-identical ones, show you where they last saw it, and remind you about it when you look at it.

The part that tells lookalikes apart is a model **we trained ourselves**, one technique at a time, measuring what each one added. Three students built it for CS366 Introduction to Artificial Intelligence.

## What it does

<img src="docs/images/which-one-is-mine.jpg" alt="Presentation slide: a row of nine coloured bottles. One red bottle is outlined in pink and labelled yours." width="100%">
<sub>A scripted example from our presentation, not a live result.</sub>

| Say or do | What happens | What does the work |
|---|---|---|
| Look at your bottle | Only yours gets your label | **Our trained model** |
| "This is my charger" | Learns it from about 10 pictures, with no retraining | **Our trained model** |
| "Where are my keys?" | Says when they were last seen, with a photo from that moment | **Our trained model** and a log of sightings |
| Look at your bag | "Pack the charger" pops up and is read aloud | **Our trained model** and your reminders |
| "This is Sara" | Learns a face only when you name it; everyone else stays "unknown" | Ready-made face models |
| "What does this sign say?" | Answers from one picture, sent only because you asked | A cloud vision model |
| "Forget Sara" | Deletes the saved face and memories, and says what may remain | The memory on your laptop |

## See it running

<img src="docs/images/mission-control.jpg" alt="Mission control page: live headset video of coloured bottles with one found by the detector, a command box, and panels for what is in view, reminders and the models in use." width="100%">
<sub>The real app and models. A stock photo stands in for the headset camera, and no item has been taught yet, so the detector only says "bottle".</sub>

```mermaid
flowchart LR
  P["iPhone in a VR box"] -- "camera pictures" --> D
  subgraph L["Your laptop"]
    D["Find objects<br/>YOLO-World"] --> M["Which one is it?<br/>our trained model"]
    D2["Find faces<br/>YuNet + SFace"] --> DB
    M --> DB[("Memory<br/>SQLite")]
  end
  P --> D2
  DB -- "labels and reminders" --> P
  L -. "only when you speak or ask" .-> C["Cloud AI"]
```

**Privacy is part of the design.** The live video, face fingerprints and memory database stay on your laptop. Your spoken command, one picture per question, and the records that match a memory question can go to the cloud, and one setting turns that off. Strangers are never learned. See the [privacy rules](RULES.md#2-privacy-and-security-never-break-these-if-a-task-seems-to-need-it-stop-and-ask).

## The training ladder

Each step, or **rung**, adds one technique to the one before it. We kept every result, including the steps that made things worse.

<img src="docs/images/training-ladder.jpg" alt="Chart of all nine training rungs with their validation scores. The same numbers are in the table below." width="100%">

The score is **Recall@1**: how often the closest match is the right item. *Catalogue* uses product photos of items the model never trained on. *Moved* teaches an item in one place and looks for it in another.

| Rung | What it adds | Catalogue | Moved |
|:-:|---|:-:|:-:|
| 0 | A small network trained from nothing | 0.469 | |
| 1 | DINOv3-small as Meta released it, no training | 0.762 | 0.818 |
| 2 | A simple classifier on top | 0.705 | |
| 3 | Fine-tuning the last 2 of 12 blocks | 0.815 | |
| 4 | Practising on the hardest lookalikes | 0.914 | |
| 5 | The best of five training losses | **0.916** | |
| 6 | The best of ten fine-tuning styles, blended with the original | 0.892 | 0.596 |
| 7 | Blur, low light, tilt and room backgrounds | 0.870 | 0.761 |
| 8 | More training on objects filmed in many places | 0.817 | **0.959** |

**What surprised us:** getting better at catalogue photos made the model *worse* at finding an item after it moved (0.818 down to 0.596). Rungs 7 and 8 won that back by giving up some catalogue score. The app uses rung 8.

**How far to trust these numbers**
- They are **validation** scores, which we also used to make choices. The final test sets have not been scored yet.
- Rung 8 trained on the same 50 objects as the *moved* check, filmed in other places, so its 0.959 is flattering.
- Rungs 0 and 3 are single runs. Rungs 4 to 8 are the average of three.

Every number comes from [`results/`](results/), and every run has a settings file in [`configs/`](configs/).

<table>
<tr>
<td width="50%"><img src="docs/images/watch-it-learn.jpg" alt="Presentation slide: each dot is a photo. After training, the pink dots for one can sit together, away from four lookalike cans."></td>
<td width="50%"><img src="docs/images/model.jpg" alt="Presentation slide: how one photo becomes 128 numbers, through DINOv3-small and our own small head."></td>
</tr>
<tr>
<td><sub>After training, photos of one can gather together, away from its lookalikes.</sub></td>
<td><sub>One photo becomes 128 numbers. We trained the pink parts.</sub></td>
</tr>
</table>

## Try it

You need [uv](https://docs.astral.sh/uv/), which installs Python and the libraries for you.

**Check that it works.** This makes fake pictures, trains a tiny model on your processor and scores it. It needs no dataset or model download.

```bash
git clone https://github.com/iMedoV8/Zen-Glasses.git
cd Zen-Glasses
make setup
make smoke
```

**Open the app with example detections.** It needs a local certificate from [mkcert](https://github.com/FiloSottile/mkcert), because phones only share their camera with secure pages.

```bash
mkcert -install
mkdir -p certs
mkcert -cert-file certs/brain.pem -key-file certs/brain-key.pem localhost 127.0.0.1
ZEN_DETECTIONS=fake make brain
```

Then open <https://localhost:8443>.

**Use the real glasses.** You also need an iPhone, a VR box with an open front, and the model files. Download our trained model ([`iMedoV8/Zen`](https://huggingface.co/iMedoV8/Zen), under Meta's DINOv3 licence) into `artifacts/zen-ft/` with `make download-model` — it verifies the file's SHA-256 checksum before installing — or train your own with the same settings. Follow [Starting the brain](docs/README.md#starting-the-brain) and [Run the pipeline](docs/README.md#run-the-pipeline).

On an M5 MacBook Air, the app processes 12.5 pictures a second and shows a reminder in 1.1 seconds, measured on fixed test pictures ([speed results](results/speed.csv)).

## Find your way around

| Folder | What is inside |
|---|---|
| [`src/zen_glasses/`](src/zen_glasses/) | The app and all the training code |
| [`configs/`](configs/) | The settings for every training run |
| [`results/`](results/) and [`splits/`](splits/) | The scores, and exactly which pictures were used for what |
| [`study/training-notebooks/`](study/training-notebooks/) | 13 notebooks that explain the training code step by step |
| [`presentation/`](presentation/) | The animated presentation; it opens offline |
| [`docs/`](docs/README.md) | The design, requirements and build plan |
| [`specs/`](specs/) | How each feature was planned before it was built |

## Contributing

Bug reports and improvements are welcome. Start with [CONTRIBUTING.md](CONTRIBUTING.md), and report security problems [privately](SECURITY.md).

## Licence

Our code is under the [MIT licence](LICENSE). Some parts we build on have their own terms:

- **The object detector uses [Ultralytics](https://github.com/ultralytics/ultralytics), which is AGPL-3.0.** If you share the app with it, or let others use it over a network, the AGPL's terms can apply to the whole app. Replace the detector or get an Ultralytics licence if that doesn't suit you.
- **DINOv3 has Meta's own licence.** It also covers models trained from it, including [our published model on Hugging Face](https://huggingface.co/iMedoV8/Zen) (**Built with DINOv3**, intended for research and non-commercial use).
- **The datasets are not included**, and some allow only research or non-commercial use.

The full list is in [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).

## Thanks

To the teams behind [DINOv3](https://github.com/facebookresearch/dinov3), [Stanford Online Products](https://cvgl.stanford.edu/projects/lifted_struct/), [CORe50](https://vlomonaco.github.io/core50/), [PODS](https://huggingface.co/datasets/chaenayo/PODS), [YOLO-World](https://github.com/AILab-CVC/YOLO-World), [PyTorch](https://pytorch.org) and [timm](https://github.com/huggingface/pytorch-image-models). We built this with AI coding assistants; the working rules we gave them are in [AGENTS.md](AGENTS.md).
