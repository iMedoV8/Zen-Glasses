# 15 — ML design: the training ladder in full

> **In short.** Everything about the model we train: the task, the data, the model structure, each rung of the training ladder, the losses, how we search settings, how much computer time it needs, and the checks that catch training bugs. This is the most graded part of the project (40%).
>
> **Who reads it:** Member 1 in detail; everyone should understand the ladder table.

| Field | Value |
|---|---|
| Basis | ML design document practice (problem framing → data → model → training → evaluation → deployment → monitoring); Google ML Test Score for readiness |
| Requirements | all "Training ladder" requirements, all "Data" requirements, all "Repeatable experiments" requirements |
| Decisions | [Decision 1 (similarity model, not a classifier)](adr/0001-metric-learning.md), [Decision 2 (DINOv2 as the starting model)](adr/0002-dinov2-backbone.md), [Decision 3 (Stanford Online Products as training data)](adr/0003-stanford-online-products.md), [Decision 11 (where training runs, open)](adr/0011-training-compute.md) |
| Evaluation details | [`17-experiment-and-evaluation-protocol.md`](17-experiment-and-evaluation-protocol.md) |

## 1. Problem framing

| Question | Answer |
|---|---|
| Task | Instance-level visual recognition of everyday items, including near-identical lookalikes |
| ML formulation | Deep metric learning: learn `f(image) → ℝ^d` (L2-normalised) so same-instance images are close; recognise by nearest neighbour against a gallery with a calibrated threshold |
| Why not classification | Must add new items without retraining and must say "not sure" (Decision 1 (similarity model, not a classifier)) |
| Inputs | RGB object crops (from YOLO-World), resized to 224 × 224 |
| Output | Embedding (128-d after the projection head; 384-d for frozen DINOv2) |
| Decision | Name = gallery entity with highest similarity if ≥ threshold, one-to-one within a frame |
| Success metric (offline) | Recall@1 on unseen classes and on lookalike groups; MAP@R |
| Success metric (online) | Correct / wrong / missed in reminder trials; trigger latency |
| Cost of errors | Wrong name (false positive) is worse than no name → threshold tuned for precision ≥ 0.95 |

## 2. Data

| Dataset | Use | Size | Split |
|---|---|---|---|
| SOP | Main training, validation, unseen-class test | 59,551 train / 60,502 test images | Official class-disjoint; validation = 10% of training classes (≈ 1,130 classes), fixed seed |
| Zen Lookalikes | Stage-2 training, real-world test | Target ≥ 4 groups × 3–4 items × 4 sessions | Sessions s1–s2 train, s3 validation, s4 test (new room) |
| Headset clips | Egocentric test only | Target ≥ 10 walk-throughs | Test only |
| Fake data | Smoke tests | Tiny | — |

Preprocessing and documentation: [`16-data-management-plan.md`](16-data-management-plan.md).

## 3. Model

```mermaid
flowchart LR
    img[crop 224×224] --> bb[Backbone<br/>DINOv2-small ViT-S/14<br/>or ResNet-18]
    bb -->|CLS token 384-d<br/>or pooled 512-d| head[Projection head<br/>Linear → BN → ReLU → Linear 128]
    head --> norm[L2 normalise]
    norm --> emb[embedding ∈ ℝ¹²⁸]
```

| Part | Choice |
|---|---|
| Backbone | DINOv2-small (pretrained, self-supervised); ResNet-18 random init for rung 0 |
| Trainable parts | Rung-dependent: none / last 2 blocks / all / LoRA adapters |
| Head | 2-layer MLP to 128-d (rungs 3+); none for rungs 1–2 |
| Similarity | Cosine |
| Runtime | One forward pass per crop; batch all crops of a frame |

## 4. The training ladder

Each rung adds **one** technique to the best configuration so far and is compared with the rung before it on the same splits and metrics.

| Rung | Technique | What it shows | Trainable | Loss | Mining | Augment | Data |
|---|---|---|---|---|---|---|---|
| 0 | From scratch | Value of pretraining | ResNet-18 all | Triplet (m=0.2) | Random | Standard | SOP |
| 1 | Frozen pretrained + kNN | Off-the-shelf baseline | None | — | — | — | — |
| 2 | Linear probe | Supervised signal on frozen features | Logistic regression | Cross-entropy | — | — | SOP train classes |
| 3 | Fine-tune last 2 blocks | Value of fine-tuning | Last 2 blocks + head | Triplet | Random | Standard | SOP |
| 4 | + Batch-hard mining | Value of hard examples | as 3 | Triplet | Batch-hard | Standard | SOP |
| 5 | Loss comparison | Which objective fits | as 4 | Contrastive · Triplet · Multi-similarity · ArcFace · SupCon | Loss-specific | Standard | SOP |
| 6 | Fine-tuning style | How much to adapt | last-2 · full · LoRA (r ∈ {4,8,16}), ± LLRD | Best of 5 | Best of 5 | Standard | SOP |
| 7 | Head-camera augmentation | Robustness to headset footage | Best of 6 | Best of 5 | Best of 5 | + motion blur, low light, tilt, crop jitter | SOP |
| 8 | Stage 2 on our data | Adaptation to the wearer's items | Best of 7 (lower LR) | Best of 5 | Best of 5 | as 7 | Zen Lookalikes s1–s2 |

Rung 2 note: a linear probe classifies training classes; for retrieval on unseen classes its penultimate (probe-input) features are used with the probe's learned scaling, as in the prototype's baseline B. Rung 2 is reported on Zen Lookalikes (known classes) and on SOP with that caveat stated.

### 4.1 Losses (rung 5)

| Loss | Reference | Key hyperparameters |
|---|---|---|
| Contrastive | Hadsell et al., 2006 | positive margin, negative margin |
| Triplet | Schroff et al., 2015 | margin m |
| Multi-similarity | Wang et al., 2019 | α, β, λ, ε (mining) |
| ArcFace | Deng et al., 2019 | scale s, margin m; class-centre LR |
| SupCon | Khosla et al., 2020 | temperature τ; two views per image |

Implementation: `pytorch-metric-learning` (Musgrave et al.) is proposed to avoid re-implementing losses and miners; the prototype's own triplet loss stays as a cross-check.

### 4.2 Head-camera augmentation (rung 7)

| Transform | Range | Mimics |
|---|---|---|
| Motion blur | kernel 3–15 px, random angle | Head movement |
| Brightness/gamma | gamma 1.2–2.5, brightness −40% | Indoor low light |
| Rotation (tilt) | ±25° | Tilted head |
| Random resized crop | scale 0.4–1.0, aspect 0.75–1.33 | Partial views, distance |
| JPEG compression | quality 40–90 | Phone streaming at 640 px |
| Gaussian noise | σ 0–0.05 | Phone sensor noise |

Standard augmentation (rungs 0–6): random resized crop (scale 0.6–1.0), horizontal flip, colour jitter (0.2).

## 5. Training procedure

| Setting | Default (searched where marked) |
|---|---|
| Batch | P × K = 32 × 4 (searched P ∈ {16, 32, 64}) |
| Optimiser | AdamW, weight decay 0.05 (searched 0.01–0.1) |
| Learning rate | Head 1e-3, backbone 1e-5 (searched log-uniform 1e-6–1e-4); cosine schedule, 1 epoch warm-up |
| LLRD | Decay 0.65–0.9 per block (rung 6) |
| Epochs | Up to 20 on SOP; early stopping on validation Recall@1 (patience 3) |
| Mixed precision | bfloat16 / float16 where supported |
| Seeds | Search with seed 0; final configuration with seeds {0, 1, 2} |
| Checkpoint | Best validation Recall@1 |

### 5.1 Hyperparameter search (`train-tune-on-validation`)

- Optuna TPE sampler, median pruner, ≤ 20 trials per rung, on a **class subset** of SOP training (e.g. 30% of classes) to fit the compute budget; objective = validation Recall@1.
- Search space per rung is stored in the rung's config. The search never reads test data; the launcher refuses `split: test` in search mode (`repeat-test-once`).

### 5.2 Cross-validation

- SOP: 3 class-disjoint folds over training classes for the final configuration of rungs 3–7 (mean ± std of validation Recall@1); test reported once.
- Zen Lookalikes: leave-one-session-out over the training sessions (s1, s2, s3) for rung 8 tuning; s4 stays test-only.

### 5.3 Compute budget (estimates, to verify in quick test "Training time")

| Item | Estimate |
|---|---|
| Frozen feature extraction (rungs 1–2), SOP | < 1 h, cached once |
| One fine-tuning epoch, SOP, DINOv2-small, last 2 blocks | 15–40 min laptop MPS; less on a cloud GPU |
| Rung 0 (ResNet-18 from scratch, 20 epochs) | 4–8 h laptop |
| Search per rung (20 trials × ~3 short epochs on subset) | 3–6 h |
| Whole ladder | ~40–80 h total → needs Decision 11 (where training runs, open) decision |

## 6. Threshold calibration and export

- Threshold per runtime model (`train-threshold`): maximise F1 for "named correctly vs not named" with precision ≥ 0.95 on validation (SOP val for the generic model; s3 for the stage-2 model).
- Export (`train-export`): `artifacts/zen-ft/` with `model.safetensors`, `manifest.json` (name, trained_by "us", dim, threshold, sha256, source run, metrics), and a gallery for trained items. `artifacts/dinov2-frozen/` is exported the same way for the switch.

## 7. Evaluation (summary)

Three test sets × all rungs × Recall@1, Recall@5, MAP@R with 95% bootstrap CIs; lookalike Recall@1 on Zen Lookalikes s4; clean-vs-headset gap; few-shot enrolment curve (1, 3, 5, 10 examples) ours vs frozen. Full protocol and statistical tests: [`17-experiment-and-evaluation-protocol.md`](17-experiment-and-evaluation-protocol.md).

## 8. Deployment and inference

| Concern | Design |
|---|---|
| Loading | Brain loads `artifacts/*/manifest.json` at start-up, checks sha256 |
| Device | MPS / CUDA / CPU automatically |
| Batching | All crops of a frame in one batch |
| Latency budget per frame | Detector ~100 ms, embeddings ~40 ms, faces ~40 ms, rest ~20 ms (estimates) → ~4–5 FPS |
| Switch | Trained and frozen matchers both loaded; switch is a pointer swap |

## 9. Monitoring during the demo

FPS and latency (audience metrics); share of detections labelled vs unsure; command path (cloud LLM / Ollama / fallback) and how many requests went to the cloud. No production monitoring beyond the course.

## 10. ML Test Score readiness (selected tests)

Breck et al. (2017) group 28 tests into data, model, infrastructure and monitoring. Planned coverage:

| Section | Test (paraphrased) | How |
|---|---|---|
| Data | Feature/data expectations are captured in a schema | Split files + dataset checks (counts, image sizes, labels) |
| Data | Data pipeline has appropriate privacy controls | No people in training data; hygiene test |
| Data | Data pipeline code is tested | Unit tests for filters, splits, samplers |
| Model | Model specs are reviewed and versioned | Configs in git; experiment review checklist |
| Model | Offline proxy metrics correlate with online impact | Lookalike Recall@1 vs reminder trial correctness |
| Model | All hyperparameters have been tuned | Optuna per rung |
| Model | A simpler model is not better | Rungs 1–2 baselines in every table |
| Model | Model quality is sufficient on important slices | Lookalike groups, low light, headset |
| Infra | Training is reproducible | `repeat-run-records`, `repeat-same-result` |
| Infra | Model specification code is unit tested | Tests for heads, losses, samplers |
| Infra | The full pipeline is integration tested | Fake-data smoke test in CI |
| Infra | Model quality is validated before serving | Export refuses a model below rung-1 Recall@1 on validation |
| Monitoring | Training and serving features are consistent | Same preprocessing function used by pipeline and brain (test) |
| Monitoring | Computational performance has not regressed | FPS benchmark per pull request touching perception |

## 11. Risks specific to ML

| Risk | Mitigation |
|---|---|
| Lookalikes too easy (ceiling) | Quick test "Lookalike difficulty"; choose harder items |
| SOP → headset domain gap | Rung 7 augmentation; rung 8 stage 2; report the gap |
| Overfitting stage 2 on few items | Low LR, early stop on s3, report s4 only once |
| Compute overrun | Subset search, cached features, seeds only for final configs |
| Leakage | Split files, overlap test, launcher guard, review checklist |
