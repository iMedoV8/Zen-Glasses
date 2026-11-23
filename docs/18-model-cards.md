# 18 — Model Cards

| Field | Value |
|---|---|
| Basis | Mitchell et al., "Model Cards for Model Reporting" (FAT* 2019) |
| Rule | Every model the brain loads has a card. Numbers are filled from `results/` after evaluation; until then they read *not measured* |

Cards: [1 Zen object embedding model (trained by us)](#1-zen-object-embedding-model-zen-ft) · [2 Frozen DINOv2-small](#2-frozen-dinov2-small-dinov2-frozen) · [3 YOLO-World](#3-yolo-world-detector) · [4 YuNet + SFace](#4-yunet--sface-faces) · [5 faster-whisper](#5-faster-whisper-speech-to-text) · [6 Local language model](#6-local-language-model-ollama)

---

## 1. Zen object embedding model (`zen-ft`)

| Section | Content |
|---|---|
| **Trained by** | **Us** (Zen Glasses team) |
| Model details | DINOv2-small backbone + 2-layer projection head to 128-d, L2-normalised. Final configuration = best ladder rung (expected rung 8). Version, date, run ID: *to fill* |
| Training | SOP training classes (rungs 3–7), then Zen Lookalikes s1–s2 (rung 8); loss, mining, fine-tuning style and augmentation from the ladder; see [`15-ml-system-design.md`](15-ml-system-design.md) |
| Intended use | Recognising the wearer's own everyday items, including lookalikes, in the Zen Glasses course demo; few-shot enrolment of new items |
| Out-of-scope use | Recognising people; security or safety decisions; surveillance; medical decisions (did-I answers are evidence of sight, not of action) |
| Factors | Lighting, motion blur, viewpoint, distance, item category, lookalike similarity, camera (phone vs headset) |
| Metrics | Recall@1, Recall@5, MAP@R with 95% CIs on T1 SOP test, T2 Zen Lookalikes s4, T3 headset clips; precision/coverage at threshold |
| Evaluation data | T1, T2, T3 ([`17`](17-experiment-and-evaluation-protocol.md)) |
| Quantitative results | *Not measured* |
| Threshold | Calibrated on validation for precision ≥ 0.95: *to fill* |
| Ethical considerations | Trained on product photos and objects only; no people in training data |
| Caveats | Small own dataset from one team; may fail on items unlike SOP categories; performance drops with heavy blur |

## 2. Frozen DINOv2-small (`dinov2-frozen`)

| Section | Content |
|---|---|
| Trained by | Pretrained (Meta AI; Oquab et al., 2023); not trained by us |
| Use here | Rung 1 baseline and the "untrained" side of the demo switch |
| Licence | Apache 2.0 per the official repository (to verify and link) |
| Output | 384-d CLS embedding, L2-normalised |
| Results here | *Not measured* (rung 1 rows) |
| Caveats | General features; weaker on near-identical instances (to be shown) |

## 3. YOLO-World detector

| Section | Content |
|---|---|
| Trained by | Pretrained (Cheng et al., 2024; Ultralytics distribution); not trained by us |
| Use | Proposes object boxes from text prompts (item kinds) |
| Licence | AGPL-3.0 (Ultralytics) — acceptable for this course project; to re-check for any other use |
| Version | `yolov8s-worldv2` (prototype); pinned with checksum |
| Evaluation here | Detection miss rate per clip in the preprocessing report; not separately benchmarked |
| Caveats | Prompt wording matters; small or thin objects may be missed |

## 4. YuNet + SFace (faces)

| Section | Content |
|---|---|
| Trained by | Pretrained (OpenCV model zoo; YuNet face detector, SFace recogniser — Zhong et al., 2021); not trained by us |
| Use | Detect faces; embed and match consenting enrolled people |
| Licence | Per OpenCV zoo model folders (to verify: YuNet MIT, SFace Apache 2.0) |
| Evaluation | LFW View 2 verification accuracy: *not measured*; enrolled teammates in new rooms; false triggers on non-enrolled volunteers |
| Ethical considerations | Biometric data: consent required, no storage of unknown faces, deletion on request ([`19`](19-security-privacy-threat-model-dpia.md)) |
| Caveats | Known demographic performance differences in face recognition; LFW is unbalanced; results on our 3–5 people do not generalise |

## 5. faster-whisper (speech to text)

| Section | Content |
|---|---|
| Trained by | Pretrained (OpenAI Whisper weights via faster-whisper / CTranslate2); not trained by us |
| Use | Transcribe push-to-talk audio locally |
| Model size | `small` or `base` English (decided by latency in spike S5) |
| Licence | MIT (to verify for the chosen weights) |
| Evaluation | WER on the voice set, quiet vs noisy: *not measured* |
| Caveats | Accents and room noise raise WER; audio deleted after transcription |

## 6. Local language model (Ollama)

| Section | Content |
|---|---|
| Trained by | Pretrained by its publisher; not trained by us |
| Use | Choose one tool from the fixed command set with arguments |
| Candidate | A small instruct model with tool calling (≈ 1–4 B parameters), chosen in spike S5 by intent accuracy and latency; name and licence *to fill* |
| Evaluation | Intent accuracy on the 50-command set vs the fallback parser; misuse phrases (0 out-of-set actions required) |
| Safety | Output is data: validated against the tool schema; deletions need confirmation; 5 s timeout → fallback |
| Caveats | May misparse unusual phrasing; never sees images or audio |
