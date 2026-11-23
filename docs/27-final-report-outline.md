# 27 — Final Report Outline

| Field | Value |
|---|---|
| Purpose | Fix the report structure now, mapped to the course grading criteria, so every experiment produces what the report needs |
| Due | Week 13 (final report); parts are drafted at weeks 6, 11, 12 |
| Owner | Member 3 (editor); each chapter has an author |

## Grading criteria → chapters

| Criterion (weight) | Chapters | Evidence |
|---|---|---|
| Problem selection (10%) | 1, 2 | Problem, users, why ML, related work |
| Data acquisition and preprocessing (20%) | 3 | Datasets, collection protocol, preprocessing steps and statistics, challenges, datasheets |
| Model building and implementation (40%) | 4, 5 | Training ladder: each technique, why chosen, implementation, tuning, cross-validation; system implementation |
| Evaluation and results (20%) | 6, 7 | Ladder tables with CIs, figures, system trials, error analysis, insights |
| Documentation and presentation (10%) | Whole report + appendices | Structure, clarity, code snippets, visuals, references |

## Chapters

1. **Introduction** (≈ 1 page) — the lookalike problem, the glasses, contributions (training ladder; released dataset; working system), results preview. *Author: M1*
2. **Background and related work** (≈ 1.5 pages) — instance retrieval and deep metric learning (contrastive, triplet, batch-hard, multi-similarity, ArcFace, SupCon); self-supervised backbones (DINOv2); parameter-efficient fine-tuning (LoRA); fair evaluation (Musgrave et al. 2020); smart-glasses memory aids. *Author: M1*
3. **Data** (≈ 3 pages) — SOP; Zen Lookalikes (protocol, sessions, groups); headset clips; LFW; voice set; preprocessing pipeline with counts and removal statistics; splits and leakage prevention; challenges met; datasheets summary. *Author: M1 (+M2)*
4. **Method: the training ladder** (≈ 5 pages) — problem formulation; architecture; rungs 0–8 one subsection each (what, why, configuration, hyperparameter search space, CV); threshold calibration; compute used. Code snippets: loss, sampler, mining, LoRA wrapping. *Author: M1*
5. **System implementation** (≈ 3 pages) — architecture (C4 diagrams), perception pipeline, memory and forget, reminders, enrolment, faces with consent, voice assistant with fallback, headset and audience views; what is trained by us vs pretrained. *Author: M2 + M3*
6. **Evaluation and results** (≈ 5 pages) — protocol; ladder tables on T1/T2/T3 with CIs and paired differences; loss and fine-tuning style comparisons; domain gap; few-shot curve; system trials; face check on LFW; voice WER and intent accuracy; speed. *Author: M1 (+all)*
7. **Discussion** (≈ 2 pages) — answers to RQ1–RQ8; error analysis; limitations; threats to validity (small own data, single team, pretrained components); ethics and privacy (DPIA summary). *Author: all*
8. **Conclusion and future work** (≈ 0.5 page) — summary; future work: hand-object interaction, on-device inference, assistive evaluation with real users. *Author: M3*

**Appendices:** A. Requirements summary and traceability; B. Configurations and hyperparameters per rung; C. Additional results; D. Consent form; E. Datasheet of Zen Lookalikes; F. Model cards; G. Statement of AI-assistant use and team contributions.

## Figures and tables checklist

- [ ] System overview diagram
- [ ] Data pipeline diagram + sample crops (objects only)
- [ ] Dataset statistics table
- [ ] Ladder table per test set
- [ ] Ladder bar chart with CIs
- [ ] Domain gap chart
- [ ] Few-shot curve
- [ ] Embedding animation stills (epoch 0 vs final)
- [ ] Precision–coverage curve with threshold
- [ ] System trials table
- [ ] Error analysis tags table + examples
- [ ] Trained vs pretrained table

## Writing rules

- Every number comes from `results/` (NFR-REPRO-005); cite the run.
- Say plainly what was not measured or did not work.
- Cite all sources, datasets, models and tools; state the use of AI assistants (course rule on academic integrity).
- Use the glossary terms.

## Drafting schedule

| Week | Draft |
|---|---|
| 6 | Chapter 3 (data) and challenges |
| 9 | Chapters 1, 2, 4 (method) |
| 11 | Chapter 5 (system) and rung results so far |
| 12 | Chapter 6 complete |
| 13 | Chapters 7–8, appendices, final edit |
