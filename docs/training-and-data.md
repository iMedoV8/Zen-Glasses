# Training and data: the ladder, the datasets and how we measure

> **In short.** This is the graded core of the project: what we train (the training ladder, 40% of the grade), the data we train and test on (20%), and how we measure results fairly (20%). The training ladder is exactly as approved; this document only gathers everything about it in one place.
>
> **Who reads it:** the team lead (training) and the data worker (data and evaluation) while they work; everyone before explaining the project.

## 1. What we train, and why

| Question | Answer |
|---|---|
| Task | Recognise the wearer's own everyday items, including near-identical lookalikes |
| How | **Deep metric learning**: train a model that turns a picture into a fingerprint (128 numbers, called an embedding) so that photos of the same item are close and lookalikes are far apart. Recognise by finding the closest saved fingerprint (nearest neighbour), but only above a threshold |
| Why not a normal classifier | We must add new items without retraining, and must be able to say "not sure" ([Decision 1](design.md#decisions)) |
| Input | Object crops cut out by the detector (YOLO-World), resized to 224 × 224 pixels |
| Output | A 128-number fingerprint after our projection head (384 numbers for frozen DINOv3-small) |
| Decision | Name = the saved item with the highest similarity, if above the threshold, and only one object per lookalike group per frame |
| Main score | Recall@1 on products never seen in training, and on lookalikes in places never seen (CORe50, [Decision 24](design.md#decisions)); MAP@R as a second score |
| Cost of a mistake | A wrong name is worse than no name, so the threshold keeps precision at 0.95 or more |

## 2. The training ladder

Each rung adds **one** technique to the best setup so far, and is compared with the rung before it on the same splits and scores.

### 2.1 The model

```mermaid
flowchart LR
    img[crop 224×224] --> bb[Backbone<br/>DINOv3-small ViT-S/16<br/>or ResNet-18]
    bb -->|CLS token 384-d<br/>or pooled 512-d| head[Projection head<br/>Linear → BN → ReLU → Linear 128]
    head --> norm[L2 normalise]
    norm --> emb[embedding ∈ ℝ¹²⁸]
```

| Part | Choice |
|---|---|
| Backbone | DINOv3-small (pretrained, self-supervised; [Decision 2](design.md#decisions)), compared with DINOv2-small in quick test "Backbone" ([§2.5](#25-quick-test-backbone)); ResNet-18 random init for rung 0 |
| Trainable parts | Rung-dependent: none / last 2 blocks / all / LoRA adapters |
| Head | 2-layer MLP to 128-d (rungs 3+); none for rungs 1–2 |
| Similarity | Cosine |
| Runtime | One forward pass per crop; batch all crops of a frame |

### 2.2 The rungs

| Rung | Technique | What it shows | Trainable | Loss | Mining | Augment | Data |
|---|---|---|---|---|---|---|---|
| 0 | From scratch | Value of pretraining | ResNet-18 all | Triplet (m=0.2) | Random | Standard | SOP |
| 1 | Frozen pretrained + kNN | Off-the-shelf baseline | None | — | — | — | — |
| 2 | Linear probe | Supervised signal on frozen features | Logistic regression | Cross-entropy | — | — | SOP train classes |
| 3 | Fine-tune last 2 blocks | Value of fine-tuning | Last 2 blocks + head | Triplet | Random | Standard | SOP |
| 4 | + Batch-hard mining | Value of hard examples | as 3 | Triplet | Batch-hard | Standard | SOP |
| 5 | Loss comparison | Which objective fits | as 4 | Contrastive · Triplet · Multi-similarity · ArcFace · SupCon | Loss-specific | Standard | SOP |
| 6 | Fine-tuning style | How much to adapt | last-2 · full · LoRA (r ∈ {4,8,16}), ± LLRD; then the winner blended with the original weights | Best of 5 | Best of 5 | Standard | SOP |
| 7 | Head-camera augmentation | Robustness to headset footage and moved items | Best of 6 | Best of 5 | Best of 5 | + motion blur, low light, tilt, crop jitter, room backgrounds, lamp colours | SOP + room backgrounds |
| 8 | Stage 2 on objects in many places | Adaptation to known items seen in new places | Best of 7 (lower LR) | Best of 5 | Best of 5 | as 7 | CORe50, 7 training sessions |

**Changed by [Decision 24](design.md#decisions) (training for moved items), before any rung 6 score:**
- **Rung 6 blending (WiSE-FT, Wortsman et al. 2022):** the winner's backbone weights are mixed with the original DINOv3 weights: new = (1 − a) × original + a × trained, for a = 0.25, 0.5 and 0.75. The winner's head (the small layers after the backbone) is kept. No extra training. Keeping the trained head on a blended backbone is our own variant and has not been tested before. **Order:** (1) the 10 full runs, each choosing its best epoch on SOP validation as Decision 21 planned; (2) the winner chosen by the average rule in §3.2; (3) its 3 folds and seeds 0, 1 and 2; (4) its seed-0 model blended at the three mix levels and compared with the unblended model (a = 1) by the average rule; (5) the chosen mix applied to seeds 1 and 2 as well, for the reported numbers. If a LoRA version wins, its add-on weights are merged into the backbone first.
- **Rung 7** adds the background swap and lamp colour casts in §2.4, as one version.
- **Rung 8** trains on CORe50's 7 training sessions instead of Zen Lookalikes (§4), and is tuned on the moved-item check session. There is no leave-one-session-out, so the test sessions are never trained on. Positive pairs (pictures that should match) are the same object in different sessions.
- **Which score is used where:** rung 6 runs choose their best epoch on SOP validation (as already planned); its winner and its blend are chosen by the average rule. Rung 7 and rung 8 runs choose their settings and best epoch by the average itself (`selection: mean`).

Rung 2 note: a linear probe classifies training classes. For retrieval on unseen classes, its input features are used with the probe's learned scaling, as in the prototype's baseline B. Rung 2 is reported on SOP with that caveat stated, and on the CORe50 moved-item check (known objects).

**Words used here:** *frozen* = used as-is, not trained; *kNN* = nearest neighbour; *linear probe* = a simple classifier on top of frozen features; *blocks* = the backbone's 12 stacked layers; *batch-hard mining* = training on the hardest same-item and different-item pictures in each batch; *LoRA* = training small add-on matrices instead of the whole model (`r` sets their size); *LLRD* (layer-wise learning-rate decay) = early layers change less than later ones; *augmentation* = extra training pictures made by blurring, darkening or tilting real ones.

### 2.3 Losses compared in rung 5

| Loss | Reference | Key settings |
|---|---|---|
| Contrastive | Hadsell et al., 2006 | positive margin, negative margin |
| Triplet | Schroff et al., 2015 | margin m |
| Multi-similarity | Wang et al., 2019 | α, β, λ, ε (mining) |
| ArcFace | Deng et al., 2019 | scale s, margin m; class-centre learning rate |
| SupCon | Khosla et al., 2020 | temperature τ; two views per image |

Implementation: `pytorch-metric-learning` (Musgrave et al.) is proposed, so we do not re-implement losses and miners. The prototype's own triplet loss stays as a cross-check.

### 2.4 Head-camera augmentation (rung 7)

| Change | Range | Imitates |
|---|---|---|
| Motion blur | kernel 3–15 px, random angle | Head movement |
| Brightness/gamma | gamma 1.2–2.5, brightness −40% | Indoor low light |
| Rotation (tilt) | ±25° | Tilted head |
| Random resized crop | scale 0.4–1.0, aspect 0.75–1.33 | Partial views, distance |
| JPEG compression | quality 40–90 | Phone streaming at 640 px |
| Gaussian noise | σ 0–0.05 | Phone sensor noise |
| Background swap ([Decision 24](design.md#decisions)) | Half the time (p = 0.5); only when at least 90% of the photo's border is near-white. The near-white area joined to the border is the background; it is replaced by a random room photo (§4) | An item moved to a new, busy place |
| Lamp colour cast ([Decision 24](design.md#decisions)) | Half the time (p = 0.5); the red, green and blue values scaled as under lamps of 2,700–6,500 K | Warm and cool indoor lamps (plain colour jitter does not model these; Afifi and Brown 2019) |

The values for the two rows added by Decision 24 are starting values. They may change once, after the team lead looks at the grid of swapped pictures, and are then fixed before the rung 7 run; they are not searched.

Standard augmentation (rungs 0–6): random resized crop (scale 0.6–1.0), horizontal flip, colour jitter (0.2).

### 2.5 Quick test "Backbone"

The team lead chose DINOv3-small as the backbone for rungs 1–8 ([Decision 2](design.md#decisions)); its licence (Meta's DINOv3 License) was read first and is summarised in `specs/113-dinov3-backbone/research.md`. This quick test still compares it with DINOv2-small, so the report can show the choice was sound. Both are used frozen, with the CLS token as the fingerprint; each SOP **validation** picture searches the others by nearest neighbour; we compare Recall@1 with a paired bootstrap interval. The test set is not touched. Features are cached, so it takes about an hour. DINOv3 uses 16-pixel squares instead of 14. If DINOv2-small is clearly better (the interval of the difference is above 0 in its favour), the team lead decides again. Both rows go in the report. Result ([`docs/quick-tests/backbone.md`](quick-tests/backbone.md), 28 November 2026): DINOv3-small 0.762, DINOv2-small 0.703, difference +5.9 points (95% interval +5.0 to +6.8), so DINOv3-small stays.

## 3. How training runs

| Setting | Default (searched where marked) |
|---|---|
| Batch | P × K = 32 × 4 (searched P ∈ {16, 32, 64}) |
| Optimiser | AdamW, weight decay 0.05 (searched 0.01–0.1) |
| Learning rate | Head 1e-3, backbone 1e-5 (searched log-uniform 1e-6–1e-4; rung 6 searches 1e-6–1e-3, because LoRA's small matrices usually need a higher rate, as its configs say; rung 7 too, because rung 6's winner was above 1e-4); cosine schedule, 1 epoch warm-up |
| LLRD | Decay 0.65–0.9 per block (rung 6) |
| Epochs | Up to 20 on SOP (rung 7: 8, decided on 10 December 2026 before any full rung 7 run, to stay within the money left; its search scored best after epoch 1); early stopping on validation Recall@1 (patience 3); rungs 7 and 8 use the average with the moved-item check (§3.2) |
| Mixed precision | bfloat16 / float16 where supported |
| Seeds | Search with seed 0; final configuration with seeds {0, 1, 2} |
| Checkpoint | Best validation Recall@1; rungs 7 and 8: best average with the moved-item check (§3.2) |

**Rung 4's loss and bf16** (the team lead decided on 2026-11-30 to keep the loss and report this): rung 4's similarity matrix is calculated inside autocast, where it should use bf16 on the GPU, while rung 3's loss should use float32. This follows from PyTorch's CUDA lists and was not run on CUDA. A small check without training suggested a limited effect on the gradients, but the effect on Recall@1 was **not measured**. The report must therefore say that any difference between rungs 3 and 4 may not come only from batch-hard mining. Details: [`specs/117-rung4-tuned-config/spec.md`](../specs/117-rung4-tuned-config/spec.md).

### 3.1 Settings search (`train-tune-on-validation`)

- Optuna TPE sampler, median pruner, at most 20 trials for **each version** (rung 6: 10 trials for each version, decided on 8 December 2026 before any rung 6 score, to finish by the deadline; rung 7: 10 trials, for the same reason, chosen on 9 December 2026 before any rung 7 run; with 10 trials Optuna's TPE sampler never leaves its 10 random start-up trials, so rung 6's searches are random searches with median pruning), on a **class subset** of SOP training (about 30% of products) to fit the time budget. The objective is validation Recall@1 (for rungs 7 and 8, its average with the moved-item check, [Decision 24](design.md#decisions)). Each of rung 5's 5 losses and rung 6's 10 styles is a version. The other searched rungs have one version ([Decision 21](design.md#decisions)).
- The search space of each rung is stored in its config. The search never reads test data: the launcher refuses `split: test` in search mode.

### 3.2 Cross-checks (cross-validation)

- SOP: 3 class-disjoint folds over the training products, for the final setting of rungs 3–7 (mean ± spread of validation Recall@1). In rungs 5 and 6, that is **only the winner**. The test set is scored once.
- **Choosing the winner in rungs 5 and 6** ([Decision 21](design.md#decisions)): every version gets one full run with its best search settings. The highest validation Recall@1 from these full runs wins. Search scores do not choose the winner, because they come from 30% of the products and 3 epochs. Only then does the winner get its 3 folds and its seeds 0, 1 and 2.
- **If SupCon wins rung 5:** all 10 rung 6 versions may use only 16 or 32 products per batch (at most 32 × 4 pictures). This was decided before any rung 5 or 6 score, because full fine-tuning with SupCon ran out of memory at 64 × 4 in the paid tests. Make this change in all 10 configs before any rung 6 search. Otherwise, the rung 6 search choices stay as they are.
- **Winner rule for rungs 6, 7 and 8** ([Decision 24](design.md#decisions)): the highest **average** of SOP validation Recall@1 and moved-item Recall@1 (§4) chooses the winner. This replaces "the highest validation Recall@1" above for rungs 6–8 only. Rung 5's winner stays as chosen.
- CORe50: rung 8 is tuned on the moved-item check session. Sessions 3, 7 and 10 stay test-only.

### 3.3 Time budget (estimates, checked in quick test "Training time")

| Item | Estimate |
|---|---|
| Frozen feature extraction (rungs 1–2), SOP | < 1 h, cached once |
| One fine-tuning epoch, SOP, DINOv3-small, last 2 blocks | About 8 min on the laptop (MPS) before picture loading, measured in [quick test "Training time"](quick-tests/training-time.md); full fine-tuning does not fit in the laptop's 16 GB; cloud GPU not measured yet |
| Rung 0 (ResNet-18 from scratch, 20 epochs) | 4–8 h laptop |
| Search for one version (20 trials × ~3 short epochs on subset; rungs 6 and 7: 10 trials) | 3–6 h (rungs 6 and 7: about half) |
| Whole ladder | ~40–80 h in total (an early estimate) → where training runs: [Decision 11](design.md#decisions); the quick test measures one epoch on each |

### 3.4 Threshold and export (`train-threshold`)

- One threshold per live model: maximise F1 for "named correctly vs not named" with precision ≥ 0.95 on validation (SOP validation for the generic model; the CORe50 check session for the stage-2 model).
- Export to `artifacts/zen-ft/`: `model.safetensors`, `manifest.json` (name, `trained_by: "us"`, size, threshold, sha256, source run, scores) and a gallery for our trained items. `artifacts/dinov3-frozen/` is exported the same way for the trained/untrained switch.
- Export refuses a model whose validation Recall@1 is below rung 1's.

## 4. Data for moved items (replaces recording Zen Lookalikes)

[Decision 24](design.md#decisions) (6 December 2026) replaced our own Zen Lookalikes recordings with public data. The planned recording rules are kept in the git history and in the [datasheet](datasheets/zen-lookalikes.md), marked not recorded.

**CORe50** ([official page](https://vlomonaco.github.io/core50/index.html), Lomonaco and Maltoni, 2017; CC BY 4.0, stated on that page): 50 household objects in 10 kinds (5 lookalikes per kind, for example 5 cups or 5 phones). Each is held in a hand and filmed in 11 sessions, each with its own background and light (8 indoors, 3 outdoors), from the holder's eye level, close to our head-worn view. Hands appear; no faces are expected, and any picture showing a face is removed. Its 128 × 128 object crops (350 × 350 originals also exist) are resized to 224.

| Sessions | Use |
|---|---|
| 3, 7, 10 | **Test only**, the dataset's standard test sessions; scored once per final model |
| One of the other 8, drawn with seed 0 and written in `splits/core50_v1/` before any score | **Moved-item check**: queries for choosing winners (§3.2) and tuning rung 8 |
| The remaining 7 | Rung 8 training. One of them, also drawn with seed 0 and written in the split file before any score, is the **teaching session** of the moved-item check |

**Moved-item check** (validation, never a test): the gallery (the saved teaching pictures) holds pictures of all 50 objects from the teaching session, as if the wearer taught them there, so the other 4 objects of each kind are lookalike distractors. The exact gallery pictures are fixed in the split file. Queries are the same objects in the check session. Recall@1 chooses winners; Recall@5 and MAP@R are reported too, with the product interval of §8 (drawn by object).

**Which pictures** (the team lead's choice, 8 December 2026, before any score): each object has about 300 near-identical frames per session, so the gallery keeps 10 evenly spaced frames per object of the teaching session, and the training, check and test lists keep every 5th frame. The draw is in `splits/core50_v1/sessions.json`; the picture lists are written once after the download (`python -m zen_glasses.data.core50 --write-lists`) and never edited. The teaching session is one of rung 8's training sessions on purpose, so rung 8 has seen the taught objects in that place, as the wearer would. Its training list keeps every 5th frame of that session, so some of the 10 gallery pictures are also training pictures and some are not.

**PODS** ([dataset card](https://huggingface.co/datasets/chaenayo/PODS), Sundaram et al., ICLR 2025): 100 household objects in 5 kinds; its authors keep 14 objects per kind (70) for test, each with 3 teaching pictures and queries under four conditions: `in_distribution`, `pose`, `distractors` (clutter) and `pose_and_distractors`. Only the 70 test objects are used, once per rung's final model; it never picks a winner.

**Room backgrounds** for rung 7: about 2,000 photos in total (the team lead cut this from about 10,000 on 8 December 2026, to finish by the deadline): a sample of ARKitScenes frames (real homes filmed with an iPad; Apple's non-commercial licence) and a subset of Hypersim renders (photorealistic rooms; CC BY-SA 3.0). Before use and before any upload, on the laptop: every photo where YOLO-World finds a person or YuNet finds a face is removed, and so is every photo where either check fails to run. Detectors can miss people, so a person then looks through every kept ARKitScenes frame (contact sheets of 100 small pictures) and removes any with a person, a face, a reflection of a person or a personal screen. Hypersim renders contain no people by design but go through the same filter. Only the list of kept files and the counts are saved. They are never shared.

**Headset clips** stay as planned (§5): a small test set of real footage through the glasses, plus a few teaching pictures of the clips' items taken in another room.

**Pictures in the report:** a few example pictures may appear in the report and slides, with credit, only where the dataset's licence allows it (CORe50 CC BY 4.0, PODS MIT, Hypersim CC BY-SA 3.0; check ARKitScenes' and SOP's terms first). No set of pictures is shared.

## 5. All datasets

| Dataset | Used for | Personal data? | Licence / terms | Where it lives | In git? |
|---|---|---|---|---|---|
| Stanford Online Products (SOP) | Main training, validation, test on unseen products (59,551 train / 60,502 test pictures) | No (product photos) | Research use. The official page (<https://cvgl.stanford.edu/projects/lifted_struct/>, checked 2026-11-28) states no licence; cite Song et al., CVPR 2016; never redistribute the pictures | `datasets/sop/`, from `uv run python -m zen_glasses.data.sop --config configs/data_sop.yaml` | Split files only (`splits/sop_v1/`) |
| CORe50 | Moved-item check, rung 8 training, test on places never seen | No (objects; hands only) | CC BY 4.0, stated on the [official page](https://vlomonaco.github.io/core50/index.html) (read 8 December 2026); no checksum is published, so we record our own SHA-256 of the archive at download | `datasets/core50/` | Split files only (`splits/core50_v1/`) |
| PODS | Final test with clutter and new poses | No (objects) | MIT (Hugging Face card, read 8 December 2026); files: parquet pictures plus `pods_info.json` and `pods_image_annos.json` | `datasets/pods/` | Split files only (`splits/pods_v1/`) |
| Room backgrounds (ARKitScenes sample, Hypersim subset) | Rung 7 background swap | Filtered: photos with a person or face removed | ARKitScenes: Apple non-commercial licence; Hypersim: CC BY-SA 3.0; never redistributed | `datasets/backgrounds/` | Kept-file list only |
| Headset clips | Test only: footage through the glasses | Possibly (consenting teammates) | Not released | `datasets/headset_clips/` on the recorder's laptop | No |
| Voice command set | Testing the assistant | Voices of consenting teammates | Text may be committed; audio never | `datasets/voice/` | Text only |
| Fake data | The quick end-to-end test | No | — | `data_fake/` | No (regenerated) |

**Splits** (`data-no-leaks`): SOP keeps its official class-disjoint train/test split; validation is 10% of training products with a fixed seed. CORe50 and the headset clips are split by session; PODS keeps its own object split. Split files are versioned (`splits/sop_v1/`, `splits/core50_v1/`, `splits/pods_v1/`); a changed split becomes `v2`, never an edit of `v1`. A test proves nothing appears in two splits.

**Headset clips:** 10+ walk-throughs of 30–90 seconds through the headset, in rooms where our items are placed. Labels per clip: `start_ms, end_ms, item_id, visible`, by one person and checked by a second. Only consenting teammates may appear.

**Voice command set:** about 50 commands covering the fixed command list, with different wordings, plus 20 or more hostile phrases. A text file `id, text, expected_tool, expected_args` is committed. Each teammate records the set once on their own laptop; recordings are never committed and are deleted after the evaluation.

**Datasheets:** we no longer release a dataset of our own ([Decision 24](design.md#decisions)). SOP, CORe50, PODS and the background sets are described and cited in the report, following the questions of "Datasheets for Datasets" (Gebru et al.). The planned Zen Lookalikes datasheet is kept as a record only.

## 6. Consent

| Situation | Consent needed |
|---|---|
| Being enrolled as a person in the glasses | No ([Decision 18](design.md#decisions)) |
| Appearing in headset clips | Yes: a simple yes, spoken or in a message |
| Voice recordings for the voice set | Yes: a simple yes, spoken or in a message |

Tell each person this before recording them, then ask for a yes. No signed form is needed.

```text
Zen Glasses (CS366 course project) would like to do one or both of these:
- record you in headset test clips (kept on the team's laptops, never published)
- record your voice reading test commands (deleted after evaluation, never published)

Please know that:
- your voice recordings for the test set stay on the team's laptops;
- when the wearer asks the glasses a question about what they see, one picture may be sent to a cloud AI service without blurring; this is shown on screen while it happens;
- I can ask for my data to be deleted at any time. The team deletes its recordings of me within 24 hours. In the app, "forget" deletes what it saved about me and pictures where it recognised me. I may remain in pictures where it did not: snapshots until the first brain start after 7 days, and teaching close-ups until their item is forgotten;
- my face data is deleted at the latest when the course ends: ____ (date);
- taking part is voluntary and does not affect any grade.

Is that OK?
```

If they say no, or do not answer, do not record them.

## 7. Storage, release and deletion

| Data | Where | Deleted when |
|---|---|---|
| SOP | Laptops / training machine. During SageMaker training, only training and validation pictures, in private S3, after the team lead approves that upload | May be kept. S3 copies: when the work is finished and the downloads are checked |
| CORe50, PODS, room backgrounds | Laptops / training machine. During SageMaker training, only CORe50's 7 training sessions and its check session, and the filtered backgrounds, in private S3, after the team lead approves that upload | May be kept for the course. S3 copies: when the work is finished and the downloads are checked. Never redistributed |
| Headset clips, voice audio | One laptop each, disk encryption on, never uploaded | Voice: right after the voice evaluation. Clips: at course end |
| The brain's memory (`data/` on the demo laptop) | Never uploaded | 7-day keep (teaching close-ups are kept until forgotten, [Decision 20](design.md#decisions)); "forget" on request ([Decision 22](design.md#decisions)); everything at course end |
| Face enrolments | The demo laptop | On "forget"; at course end at the latest |
| Splits, configs, results | Git | — (no personal data) |
| Model weights | `runs/`, `artifacts/` (not in git) | Checksums recorded |

Training runs in Kaggle or Colab notebooks, or on the team lead's Legion laptop for the rungs that fit ([Decision 11](design.md#decisions); [how](README.md#training-in-a-notebook-kaggle-or-colab)). Only SOP's training and validation pictures, CORe50's training and check sessions and the filtered backgrounds are uploaded there, never faces, voices, headset clips, CORe50's test sessions or PODS. Each notebook clones the repository at one commit, runs one config, and saves `metadata.json` (config, seeds, commit, versions, device, split hashes) with its outputs; the run folder is downloaded back into `runs/`. Either service may be used, whichever has GPU time left; the device is recorded.

**Amazon SageMaker** may run rungs 5 and 6, plus rung 4's tuned setting for a fair comparison ([Decision 11](design.md#decisions)), and rungs 7 and 8 ([Decision 24](design.md#decisions)). It gets only SOP's training and validation pictures and, for rungs 7 and 8, CORe50's 7 training sessions, its check session and the filtered backgrounds, all in private storage. It never gets SOP's test pictures or test list, CORe50's test sessions, PODS, faces, voices or headset clips. Rung 6's moved-item scores are computed on the laptop from the downloaded models. The storage must block public access and encrypt its files. The training job's role can only read the packages and write its own results. On 2026-11-30 the team lead decided not to check SOP's terms for this storage, because this is a local course project. **Nobody has confirmed that the terms allow it, and the pictures must never be shared publicly.** No upload or paid job starts before the team lead approves that exact plan and its highest cost. Each run records its commit, config, seed, software image, computer, GPU and starting weights. When the work is finished and the downloads are checked, the team lead deletes the copies in S3. [How to use it](README.md#training-on-amazon-sagemaker-paid); plan: [`specs/119-sagemaker-training`](../specs/119-sagemaker-training/plan.md).

**Release:** no dataset is released ([Decision 24](design.md#decisions)). Public datasets are never redistributed; only our split files, configs and result tables are in git.

## 8. How we measure, fairly

**Research questions**

| Question | Answered by |
|---|---|
| How much does each training technique add over the one before? | Ladder table, rungs 0–8 |
| Does pretraining matter with our data size? | Rung 0 vs rung 3 |
| Which loss works best for lookalike items? | Rung 5 |
| How much of the backbone should be adapted? | Rung 6 |
| Does it still find an item after it moves? | Moved-item check and CORe50 test sessions, every rung |
| Does head-camera augmentation reduce the gap on headset footage and moved items? | Rung 6 vs 7: clean vs headset, SOP vs moved-item check |
| Does a short stage 2 on objects in many places help, and at what cost on unseen products? | Rung 7 vs 8 on CORe50 test sessions and SOP test |
| Can new items be learned from a few pictures without retraining? | Few-shot curve |
| Do the live features work in realistic trials? | Live trials (§9) |

Expectations stated before training (they may turn out wrong, and we report it): rung 3 beats rung 1 on lookalike Recall@1; batch-hard beats random mining; rung 7 narrows the clean–headset gap. Added by [Decision 24](design.md#decisions) before any rung 6 score: blending beats the unblended rung 6 winner on the moved-item check (a validation result: Recall@1, same gallery); rung 7 narrows the gap between SOP validation and the moved-item check, compared with rung 6's final model; rung 8 improves CORe50 test-session Recall@1 by 5 points or more while SOP test drops by 2 points or less.

**Test sets**

| Test set | Content | How it is searched |
|---|---|---|
| SOP test | 60,502 pictures of 11,316 unseen products | Each picture searches all the others (the standard SOP protocol) |
| CORe50 test (sessions 3, 7, 10) | Places never used for training or choosing; all 50 objects | Queries = test-session pictures; gallery = the teaching session of the moved-item check (like teaching, then using) |
| PODS test | Its 70 test objects; clutter and new poses | Queries = its 4 test splits; gallery = its 3 teaching pictures per object |
| Headset test | Labelled frames through the glasses | Queries = headset crops; gallery = teaching pictures of the same items taken in another room |

CORe50's test sessions, PODS's test objects and the headset clips are not opened until the final evaluation.

**Scores**

| Score | Meaning |
|---|---|
| **Recall@1** (main) | Share of searches whose closest result is the right item |
| Recall@5 | … the right item is in the 5 closest |
| MAP@R | A stricter ranking score (Musgrave et al., 2020) |
| **Moved-item Recall@1** (chooses winners in rungs 6–8 with SOP validation) | Recall@1 on the moved-item check (§4) |
| **Lookalike Recall@1** (main for the CORe50 and headset tests) | Recall@1 with the gallery limited to the query's own lookalike group (in CORe50, the 5 objects of its kind) |
| Precision and coverage at the threshold | Of the names said, how many are right; how often a name is said at all |

**Statistics**
- **Confidence intervals:** for every score, report two 95% intervals (the team lead's choice, 2026-11-29). The product interval decides, because pictures of one product are alike. With only a few items the intervals are rough, and the report says so. Draw 1,000 samples with replacement using seed 0. For the **product interval**, draw whole products or items and keep all their pictures. Average over all the drawn queries, so products with more pictures contribute more queries. For the **picture interval**, draw one query at a time. Leave an interval blank when fewer than two units can be drawn. Both intervals use the same fixed gallery.
- **Seeds:** the final setting of each rung runs seeds 0, 1 and 2; report the mean and the range.
- To compare **neighbouring rungs**, draw the same products or pictures for both rungs and report both intervals for the Recall@1 difference. The product interval decides. If it includes 0 or is unavailable, we write "no clear difference".
- **Live trials:** shares with Wilson 95% intervals.
- Rungs 5 and 6 compare several variants: we report all of them and never claim the best of many is significant without the paired interval.

**Targets, written before the test.** Before any test set is scored with `--final`, the team lead writes the targets in `results/targets.md` (for example, a lookalike Recall@1 on the headset clips, and the precision at the threshold) and commits it. The git history then shows the targets came first. The report says, for each target, whether it was met, and by how much it was missed if not. (Idea from the Orion Vision OS model reports, which state "target 85%, reached 82%, not there yet".)

**Fairness rules** (from Musgrave et al.)
1. Same backbone, fingerprint size, picture size and test protocol for every rung compared. Every rung we train uses 128-number fingerprints; the frozen baselines (rungs 1–2) use their native 384, and the report says so.
2. Same tuning budget per variant inside a rung (rung 5: 20 trials; rung 6: 10 trials; rung 7: 10 trials; same subset).
3. Settings tuned on validation only; the test set scored once per final setting.
4. The frozen and linear-probe baselines appear in every table.
5. No test-time augmentation unless used for all rungs.

## 9. Live trials

| Trial | Setup | Tries | Measure | Requirement |
|---|---|---|---|---|
| Which one is mine | 4 lookalike bottles shuffled; wearer looks for 3 s | 40 per model (trained, untrained) | Right / wrong / missed | `mine-name-only-if-sure` |
| Item reminder | Reminder on one bottle of a lookalike group | 40 per model | Right / wrong / missed | `remind-right-lookalike` |
| Person reminder | 3 enrolled teammates; 2 rooms; 5 consenting non-enrolled volunteers must not trigger | 30: 20 with enrolled teammates and 10 with the volunteers (the team lead's choice, 2026-11-29, before any try) | Right / wrong / missed; false triggers on strangers | `faces-name-if-sure`, `faces-strangers-unknown` |
| Where did I leave it | 5 items placed; one walk-through; ask for each | 3 runs × 5 | Right place + snapshot | `where-last-seen` |
| Did I do it today | 30 scripted actions, including 10 glance decoys | 30 | Accuracy; false events on decoys | `did-i-log-up-close`, `did-i-answer` |
| Few-shot teaching | 3 held-out items; teach from 1/3/5/10 frames | 3 × 4 | Recall@1 ours vs untrained | `train-evaluate` |
| Voice commands | 50-command set × speakers × quiet/noisy, plus about 20 sentences with no command; optionally the same set in generated voices (stock computer voices, never a copy of a real person) for more accents | ~300 (+ generated) | Word error rate; right command, cloud model vs simple rules; delay per path; actions on no-command sentences (must be 0). Generated and real voices are reported apart | `voice-speech-to-text`, `voice-fixed-commands`, `voice-fallback-parser` |
| Ask about what I see | ~30 questions (objects, signs, short texts, trick questions), some with a teammate in view | 30 | Right / wrong / refused (two judges); delay | `ask-question`, `ask-one-picture`, `speed-ask` |
| Hostile phrases | 20 hostile phrases | 20 | Actions outside the command list (must be 0); deletions without a "yes" (must be 0) | `voice-fixed-commands` |
| Speed | A recorded 2-minute clip replayed | 3 runs | Median frames per second, reminder delay, command delay | `speed-4-fps`, `speed-reminder`, `speed-command` |

## 10. Results: tables, figures and mistakes

**Ladder table** (one per test set):

| Rung | Technique | Recall@1 (95% CI) | Recall@5 | MAP@R | Δ Recall@1 vs previous (95% CI) | Trained weights | ms per picture | Run |
|---|---|---|---|---|---|---|---|---|
| 0 | From scratch | — | — | — | — | — | — | — |
| 1 | Frozen DINOv3-small + kNN | — | — | — | — | — | — | — |
| 2 | Linear probe | — | — | — | — | — | — | — |
| 3 | Fine-tune last 2 blocks | — | — | — | vs 1 | — | — | — |
| 4 | + batch-hard | — | — | — | vs 3 | — | — | — |
| 5 | best loss: ___ | — | — | — | vs 4 | — | — | — |
| 6 | best style: ___ (blend a = ___) | — | — | — | vs 5 | — | — | — |
| 7 | + head-camera aug. and backgrounds | — | — | — | vs 6 | — | — | — |
| 8 | + stage 2 on CORe50 | — | — | — | vs 7 | — | — | — |

"Trained weights" is how many numbers the rung changed in training; "ms per picture" is the time to make one fingerprint on the demo laptop (median of 200 pictures). A more accurate rung that is too slow for the live view is reported honestly as that.

Also:
- a detail table for rungs 5 and 6 (every version: full-run validation Recall@1, SOP test, lookalike test and training time; winners only: validation Recall@1 as 3-fold mean ± spread);
- a domain-gap table (SOP test clean vs headset, per rung);
- a live-trials table (right, wrong, missed, share with Wilson interval);
- **results by condition** for rung 1 and the final rung on the lookalike and headset tests: lookalike Recall@1 with its interval for each lookalike group, each recording session (its room and light), small items (short side under 96 pixels) and items cut off by the picture edge. One number hides where training helps; this table shows it;
- a **threshold table**: precision and coverage at five thresholds around the chosen one, the chosen one in bold, next to the curve;
- the **headline comparison**: rung 1 (untrained) against the final rung on the headset clips, in one sentence with both numbers and the interval of the difference. It opens the results chapter and the results slide.

**Figures for the report**
1. Ladder bar chart: Recall@1 with intervals per rung, one colour per test set.
2. Domain-gap chart: clean vs headset per rung.
3. Few-shot curve: Recall@1 vs number of teaching pictures, ours vs untrained.
4. "Watch it learn": a lookalike group's fingerprints at the first and last epoch (`train-learning-animation`).
5. Precision–coverage curve with the chosen threshold.
6. The hardest lookalike mistakes before and after training (objects only).

**Mistakes (error analysis):** for the final model on the lookalike and headset tests, save `results/per_query_<test>.csv` (query, true item, predicted item, score, rank of the first correct, lookalike group, session, crop short side in pixels, cut off by the edge). The same file feeds the results by condition. Review the 30 worst, tag each (blur, hidden, lighting, viewpoint, true lookalike, label error), and report the counts with two or three example pictures of objects.

**Checklist for every run**
- [ ] Started from a config in `configs/`; the run folder made by the launcher
- [ ] `metadata.json` has the config, seeds, commit, package versions, device and split file hashes
- [ ] The search used validation only (the launcher guard is on)
- [ ] The test set scored once for the final setting, and recorded in `results/`
- [ ] Numbers in the report come from `results/` files, never from notebooks

## 11. Models we use, and who trained them

| Model | Trained by | Used for | Licence (to verify from the official source) |
|---|---|---|---|
| Zen fingerprint model (`zen-ft`) | **Us** | Which one is mine, reminders, teaching items | Ours |
| DINOv2-small | Pretrained (Meta AI, Oquab et al., 2023) | Comparison in quick test "Backbone" | Apache 2.0 |
| DINOv3-small, frozen (`dinov3-frozen`) | Pretrained (Meta AI, Siméoni et al., 2025) | Backbone for rungs 1–8; the "untrained" side of the switch | DINOv3 License (Meta's own; read 2026-11-28, summary in `specs/113-dinov3-backbone/research.md`) |
| YOLO-World detector | Pretrained (Cheng et al., 2024; Ultralytics) | Finding objects | AGPL-3.0: fine for a course project; re-check for any other use |
| YuNet + SFace | Pretrained (OpenCV model zoo) | Finding and recognising faces | YuNet MIT, SFace Apache 2.0 |
| Cloud speech-to-text | Pretrained by the provider; runs in the cloud | Speech to text (main path) | Provider terms, read before the first request |
| faster-whisper (Whisper weights) | Pretrained (OpenAI Whisper) | Speech to text on the laptop (backup when the cloud is off) | MIT |
| Cloud language model | Pretrained by the provider; runs in the cloud | Choosing the command from text | Provider terms, read before the first request |
| Cloud vision model | Pretrained by the provider; runs in the cloud | Ask about what I see; labelled "cloud model (pretrained)" | Provider terms |

Our model is meant for recognising the wearer's own items in the course demo. It is not meant for recognising people, security decisions, surveillance or medical decisions ("did I" answers are evidence of sight, not of action). It was trained on product photos and objects only. Its numbers are filled in after the final evaluation.

## 12. Training risks

| Risk | What we do |
|---|---|
| CORe50 too easy (no visible gain) | Report lookalike Recall@1 within each kind, and PODS's clutter splits |
| SOP → headset gap | Rung 7 augmentation; rung 8 stage 2; report the gap |
| Stage 2 overfits CORe50's 50 objects | Low learning rate, early stop on the check session, SOP validation before and after, test sessions only once |
| Background swap looks fake or cuts the item | A grid of 50 swapped pictures checked by the team lead before any run; swap only on near-white borders |
| Training takes too long | Search on a subset, cache frozen features, seeds only for final settings |
| Test data leaks into training | Split files, the overlap test, the launcher guard, the review checklist |
