# Implementation Plan: The recognition pipeline

**Branch**: `task/302-recognition` | **Date**: 2026-11-29 | **Spec**: [spec.md](spec.md)

## In short

```text
JPEG → check header, decode → detect (taught kinds) → crop → active model's fingerprints
     → gallery match + threshold → one name per frame → IoU tracks → same name 3 frames → detections
```

Everything from decoding on runs in one worker thread, so the server keeps answering. If a picture arrives while one is being processed, it is dropped with an error.

## Decisions

- **Switch:** both models stay loaded with their own gallery and threshold. A lock covers processing, teaching and switching, so one picture never mixes two models. The switch may wait for the current picture. It clears the steady-label history.
- **Missing models:** each slot is loaded separately. A missing or wrong package leaves its slot empty and is reported in `/api/health` in plain words, with no file paths. The active slot starts as "trained" if it loaded, otherwise "untrained".
- **Detector weights:** a `.pt` file can run code when opened, so the sha256 is checked first. The expected value is the `digest` GitHub publishes for `yolov8s-worldv2.pt` in ultralytics/assets v8.4.0 (25,923,032 bytes), read on 2026-11-29 with `gh api repos/ultralytics/assets/releases`. The CLIP text model (ViT-B/32) that YOLO-World needs comes from OpenAI's official address; the CLIP library checks the sha256 in that address when it loads the file. The brain must not download it either: if it is missing, the detector is "not ready".
- **Picture limit:** 12 megapixels, from the JPEG header. The phone sends far smaller pictures. A 2 MB JPEG can declare about 4,000 megapixels, about 13 GB once decoded.
- **Confidence:** the cosine match score, limited to 0–1 for the message. With no possible match it is 0.

## Constitution Check

- Tests first, with fake detectors and embedders. No new dependency.
- Privacy: pictures stay in memory and are never written or logged. The second-review rule (faces, forget, cloud) does not apply.
- Downloads and licences: no new download. YOLO-World stays AGPL-3.0 (fine for a course project; see `docs/training-and-data.md`).
- Experiments: pretrained and trained-by-us are kept apart by slot and named in every message. No test split is used.
- Speed: `speed-4-fps` is touched but not measured (no weights here).

## Checked with the real models (2026-11-29, M5 MacBook Air, MPS)

Run with every network connection blocked: the official YOLO-World and CLIP files (both sha256 values match) and `artifacts/dinov3-frozen` (exported from `runs/rung1`; pretrained, not trained by us). The test pictures were SOP training pictures.

- No network connection was attempted, and Ultralytics' usage statistics were off.
- Two chairs were taught with 2 pictures each. Shown one of its own teaching pictures 3 times, each got its name only on the third. This shows that the parts work together. It is **not** an accuracy result.
- A still 1280 × 720 picture with one object took 60 ms (median of 40). This is recognition only, without the phone, Wi-Fi or JPEG decoding. It is **not** the `speed-4-fps` baseline, so `results/speed.csv` was not created.
- A package with one changed bit was refused, and the terminal said "checksum mismatch".
