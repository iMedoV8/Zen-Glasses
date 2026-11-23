# 17 — Experiment and Evaluation Protocol

| Field | Value |
|---|---|
| Purpose | Fix, before any training, exactly how every number in the report is produced, so results are honest and comparable (charter anti-goals; RULES §4) |
| Basis | Musgrave, Belongie & Lim, "A Metric Learning Reality Check" (ECCV 2020) for fair metric-learning comparison; bootstrap confidence intervals; pre-registration practice |
| Requirements | FR-ML-010…015, FR-DATA-006, NFR-REPRO-001…005, NFR-PERF |

## 1. Research questions

| RQ | Question | Answered by |
|---|---|---|
| RQ1 | How much does each training technique add over the one before? | Ladder table, rungs 0–8 |
| RQ2 | Does pretraining matter for instance retrieval with our data size? | Rung 0 vs rung 3 |
| RQ3 | Which metric-learning loss works best for lookalike items? | Rung 5 |
| RQ4 | How much of the backbone should be adapted? | Rung 6 |
| RQ5 | Does head-camera augmentation reduce the gap on headset footage? | Rung 6 vs 7 on clean vs headset test sets |
| RQ6 | Does a short stage 2 on the wearer's items help, and at what cost on unseen classes? | Rung 7 vs 8 on Zen Lookalikes s4 and SOP test |
| RQ7 | Can new items be learned from a few frames without retraining? | Few-shot curve |
| RQ8 | Do the live features work in realistic trials? | System trials §6 |

Hypotheses (stated before training, may be refuted and reported as such): H1 rung 3 > rung 1 on lookalike Recall@1; H2 batch-hard > random mining; H5 rung 7 narrows the clean–headset gap; H6 rung 8 improves s4 lookalike Recall@1 by ≥ 5 points while SOP test drops ≤ 2 points.

## 2. Datasets and splits (frozen before training)

| Test set | Content | Gallery / query protocol |
|---|---|---|
| T1 SOP test | 60,502 images, 11,316 unseen classes | Each image is a query against all others (leave-one-out), standard for SOP |
| T2 Zen Lookalikes s4 | Unseen room; all items | Queries = s4 crops; gallery = enrolment examples from s1–s2 (simulates enrolment then use) |
| T3 Headset clips | Egocentric frames with labels | Queries = labelled headset crops; gallery as T2 |

Split files: `splits/sop_v1/`, `splits/lookalikes_v1/`. The split-overlap test must pass before any run. s4 and headset clips are recorded last and not opened until final evaluation.

## 3. Metrics

| Metric | Definition | Primary? |
|---|---|---|
| Recall@1 | Share of queries whose nearest neighbour has the same label | **Primary** |
| Recall@5 | … any of the 5 nearest | Secondary |
| MAP@R | Musgrave et al. (2020) | Secondary (more informative than Recall@K) |
| Lookalike Recall@1 | Recall@1 over queries from lookalike groups, gallery restricted to their group | **Primary for T2/T3** |
| Precision of naming at threshold | Of named detections, share correct | For runtime threshold |
| Coverage at threshold | Share of detections that get a name | With precision |

## 4. Statistical treatment

- **Confidence intervals:** 95% percentile bootstrap over queries, 1,000 resamples, for every metric on every test set.
- **Seeds:** the final configuration of each rung runs seeds {0, 1, 2}; report mean and the range; CIs computed per seed and on pooled predictions.
- **Paired comparison between adjacent rungs:** paired bootstrap over queries of the difference in Recall@1 (same queries for both models); report the difference with its 95% CI. A difference whose CI includes 0 is reported as "no clear difference".
- **System trials:** proportions with Wilson 95% intervals.
- **Multiple comparisons:** rung 5 and 6 compare several variants; we report all of them and do not claim significance from the best of many without the paired CI.

## 5. Fairness rules for comparisons (from Musgrave et al.)

1. Same backbone, embedding size (128), image size, and test protocol for every rung that is compared.
2. Same tuning budget per variant inside a rung (≤ 20 trials, same subset).
3. Hyperparameters tuned on validation only; test touched once per final configuration.
4. Report the frozen and linear-probe baselines alongside every table.
5. No test-time augmentation unless applied to all rungs.

## 6. System trials (live features)

| Trial | Setup | N | Measure | Requirement |
|---|---|---|---|---|
| Which one is mine | 4 lookalike bottles shuffled; wearer looks for 3 s | 40 per model (trained, frozen) | Correct / wrong / missed | FR-REC-003 |
| Object reminder | Reminder on one bottle of a lookalike group | 40 per model | Correct / wrong / missed | FR-REM-007 |
| People reminder | 3 enrolled teammates; 2 rooms; 5 non-enrolled volunteers (consenting) must not trigger | 30 | Correct / wrong / missed; false triggers on strangers | FR-FAC-002, -004 |
| Where did I leave it | 5 items placed; one walk-through; ask for each | 3 runs × 5 | Correct place + snapshot | FR-MEM-004 |
| Did I do it today | 30 scripted actions incl. 10 glance decoys | 30 | Accuracy; false events on decoys | FR-DID-001…004 |
| Few-shot enrolment | 3 held-out items; enrol from 1/3/5/10 frames | 3 × 4 | Recall@1 ours vs frozen | FR-ML-015 |
| Voice commands | 50-command set × speakers × quiet/noisy | ~300 | WER; intent accuracy LLM vs fallback | FR-VOI-002…004 |
| Misuse phrases | 20 hostile phrases | 20 | Actions outside the set (must be 0); deletions without confirmation (must be 0) | NFR-SEC-003 |
| Speed | Recorded 2-minute clip replayed | 3 runs | FPS median, trigger latency median, command latency | NFR-PERF-001…003 |
| Face check | LFW View 2 | 6,000 pairs | Verification accuracy (10-fold) | FR-FAC-002 |

## 7. Result tables (templates)

### 7.1 Ladder (one table per test set)

| Rung | Technique | Recall@1 (95% CI) | Recall@5 | MAP@R | Δ Recall@1 vs previous (95% CI) | Run |
|---|---|---|---|---|---|---|
| 0 | From scratch | — | — | — | — | — |
| 1 | Frozen DINOv2 + kNN | — | — | — | — | — |
| 2 | Linear probe | — | — | — | — | — |
| 3 | Fine-tune last 2 blocks | — | — | — | vs 1 | — |
| 4 | + batch-hard | — | — | — | vs 3 | — |
| 5 | best loss: ___ | — | — | — | vs 4 | — |
| 6 | best style: ___ | — | — | — | vs 5 | — |
| 7 | + head-camera aug. | — | — | — | vs 6 | — |
| 8 | + stage 2 | — | — | — | vs 7 | — |

### 7.2 Rung 5 detail (losses) and rung 6 detail (styles)

| Variant | Val Recall@1 (3-fold mean ± sd) | T1 Recall@1 | T2 lookalike Recall@1 | Train time |
|---|---|---|---|---|

### 7.3 Domain gap

| Rung | T1 clean | T3 headset | Gap (points) |
|---|---|---|---|

### 7.4 System trials

| Trial | Model | Correct | Wrong | Missed | Correct rate (Wilson 95% CI) |
|---|---|---|---|---|---|

## 8. Figures planned for the report

1. Ladder bar chart: Recall@1 with CI per rung, one colour per test set.
2. Domain-gap chart: clean vs headset per rung.
3. Few-shot curve: Recall@1 vs number of enrolment frames, ours vs frozen.
4. "Watch it learn": t-SNE/UMAP of a lookalike group at epoch 0 and final (FR-ML-012).
5. Precision–coverage curve with the chosen threshold.
6. Confusion examples: hardest lookalike mistakes before and after training (object images only).

## 9. Error analysis procedure

For the final model on T2 and T3: export `results/per_query_<test>.csv` (query, true, predicted, score, rank of first correct); review the 30 worst; tag each error (blur, occlusion, lighting, viewpoint, true lookalike, label error); report the tag counts and two or three image examples of objects.

## 10. Run hygiene checklist (every run)

- [ ] Started from a config in `configs/`; run directory created by the launcher
- [ ] `metadata.json` has config, seeds, commit, package versions, device, split file hashes
- [ ] Search used validation only (launcher guard on)
- [ ] Test evaluation run once for the final configuration; recorded in `results/`
- [ ] Numbers copied into the report come from `results/` files, not from notebooks

## 11. What goes into the report

Research questions, setup (data, splits, protocol), ladder tables, figures, system trials, error analysis, limitations (small own dataset, single team, pretrained components not trained by us), and the honesty statement: which parts are trained by us and which are pretrained.
