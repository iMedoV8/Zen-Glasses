# Quick test "Training time"

> **In short.** How long one training epoch takes, so we can plan where the ladder runs ([Decision 11 (where training runs)](../design.md#decisions)). On the demo laptop (M5 MacBook Air, 16 GB), one SOP epoch of DINOv3-small with the last 2 blocks trained takes about **7 minutes**. Full fine-tuning at 128 pictures per batch does **not fit** in the laptop's memory. So the ladder runs in Kaggle or Colab notebooks, as planned; their rows are not measured yet.
>
> **Who reads it:** the team lead, before booking notebook time.

## How it was measured

A throwaway script (not in the repository) timed 50 training steps after 3 warm-up steps, with batches of 32 items × 4 pictures = 128 pictures of 224 × 224 random pixels, a stand-in loss, and AdamW. It waits for the device after every step, so the times are honest. One SOP epoch is 419 steps (our 53,655 training pictures ÷ 128), so minutes per epoch = seconds per step × 419 ÷ 60. (An earlier version of this note used 465 steps, the whole official training list of 59,551 pictures before the validation products are taken out; the minutes and hours below are recomputed from the same measured seconds per step.)

**What it leaves out:** reading and decoding the JPEG pictures, augmentation, and the validation pass after each epoch. Real epochs are slower than these numbers; how much slower is measured on the first real run.

Setup: PyTorch 2.15.0, timm 1.0.31, macOS 27.2.1, device `mps`, 28 November 2026. Other apps were open and the laptop was already using a lot of swap, so the laptop numbers are on the slow side.

## Results

| Machine | Device | Model and what trains | Seconds per step | Minutes per epoch |
|---|---|---|---|---|
| M5 MacBook Air, 16 GB | MPS | DINOv3-small, last 2 blocks (rungs 3, 4, 5, 7) | 1.03 | 7.2 |
| M5 MacBook Air, 16 GB | MPS | DINOv2-small, last 2 blocks (for comparison) | 1.49 | 10.4 |
| M5 MacBook Air, 16 GB | MPS | DINOv3-small, all of it (rung 6 "full") | did not fit: about 20 GB of swap, stopped after 10 minutes | — |
| M5 MacBook Air, 16 GB | MPS | ResNet-18 from scratch, all of it (rung 0) | 1.84 | 12.8 |
| Kaggle | GPU | the same cases | not measured yet | — |
| Colab | GPU | the same cases | not measured yet | — |

DINOv3-small is faster than DINOv2-small here, as expected: at 224 pixels it has 196 picture squares to process against DINOv2's 256.

## The ladder on the laptop (worst case)

From the configs in `configs/`: each fine-tuning rung trains up to 20 epochs (early stopping after 3 epochs without improvement may end it sooner), and its settings search runs 20 trials × 3 epochs on 30% of the pictures, which costs about as much as 18 full epochs. (Rung 6 later changed to 10 trials, about 9 full epochs; this worksheet keeps the original estimate.)

| Rung | Epochs (training + search) | Laptop hours, worst case |
|---|---|---|
| 0, ResNet-18 from scratch (no search) | 20 | about 4 |
| 3, 4 and 7, last 2 blocks | 38 each | about 5 each |
| 5, five losses, last 2 blocks | 5 × 38 | about 23 |
| 6, two "last 2 blocks" variants | 2 × 38 | about 9 |
| 6, two "full" and six LoRA variants | 8 × 38 | does not fit on the laptop |

The last-2-blocks rungs alone come to roughly 45 laptop hours, before picture loading is counted. Training alone (20 epochs, about 2.4 hours) meets the speed target "one rung trains in under 3 hours" (`speed-rung-training`); training plus its search does not, on the laptop. This is why the ladder runs in notebooks.

## Still to do

- Run [`notebooks/timing.ipynb`](../../notebooks/timing.ipynb) in Kaggle, in Colab and on the Legion laptop (only random pixels or SOP go there, never faces, voices or headset clips), and fill in their rows and the GPU hours a week each service gives you.
- Measure one real epoch (with picture loading and validation) on the first real rung run, and add it here.

## How one rung runs in a notebook (Kaggle or Colab)

1. **Start a GPU notebook.** Kaggle: *Settings → Accelerator → GPU*. Colab: *Runtime → Change runtime type → GPU*. Write down which GPU you got (`nvidia-smi`).
2. **Clone the repository at one commit and install it on top of the notebook's own PyTorch.** Do **not** run `uv sync` here: on Linux our `pyproject.toml` asks for the CPU-only PyTorch build (that is what CI uses), so the run would silently train on the CPU. Keep the notebook's CUDA PyTorch and add only what it lacks, at the versions in `uv.lock`:
   ```bash
   git clone https://github.com/iMedoV8/Zen-Glasses.git && cd Zen-Glasses
   git checkout <commit>          # the commit you will report
   pip install --no-deps -e .
   pip install "timm==1.0.31" "optuna==5.1.0" "pytorch-metric-learning==3.0.4" "safetensors==0.8.0"
   python -c "import torch; assert torch.cuda.is_available(), 'no GPU: change the runtime'; print(torch.__version__, torch.cuda.get_device_name())"
   ```
   If the repository is private, give the clone a read-only GitHub token saved as a notebook secret (Kaggle: *Add-ons → Secrets*; Colab: the key icon), never typed into a cell. The notebook's PyTorch version will differ from our lock; `metadata.json` records the versions, so the run stays repeatable.
3. **Put SOP where the config expects it.** Kaggle: add SOP as a private dataset and link it, `ln -s /kaggle/input/<sop> datasets/sop`. Colab: copy it from your Google Drive, `cp -r /content/drive/MyDrive/sop datasets/sop`. The split files `splits/sop_v1/*.txt` come with the repository once the data worker's task 201 adds them.
4. **Run one config:**
   ```bash
   python -m zen_glasses.train --config configs/rung3.yaml
   ```
   The run writes `runs/<run_name>/` with `metadata.json` (config, seed, commit, versions, device, split fingerprints), `log.csv`, `best.pt` and the scores.
5. **Download the run folder** into `runs/` on your laptop (Kaggle: the *Output* tab, or `zip -r run.zip runs/<run_name>`; Colab: copy it to Drive). Check that `metadata.json` names the commit you cloned.
6. **Sessions end.** Both services stop long sessions and limit weekly GPU time, so one notebook runs one rung. If a session ends, start again from step 1; nothing resumes half-way.

These steps are written from the code and the services' settings pages; they have not yet been tried end to end in a notebook. The first Kaggle run of the timing script checks them.
