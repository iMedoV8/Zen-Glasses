# Quick test "Face live check"

> **In short.** A first live check of the **pretrained** face models (YuNet `2026may` finds faces, SFace `2021dec` makes fingerprints) with the laptop camera, for task 307. One person, the team lead, agreed and was tested. Teaching worked first time, and the person was named in **92% to 99%** of one-face pictures in each condition, with the starting cutoff of 0.363. Face work took about **8 ms per picture** with one face. This is **not** an accuracy result: only one person was tested, and nobody who was never taught.
>
> **Who reads it:** the team lead, before the demo and before changing the face cutoff.

## How it was measured

`scripts/face_live_check.py` uses the app's own face code (`perception/faces.py`) and the real teaching rules: 10 clear pictures of one face within 10 seconds, each matching the first. It keeps everything in memory. **It saved no pictures, fingerprints or database rows**, and it forgot everyone when it closed. It prints only counts, times and the taught person's own scores. A face is named only after 3 matching pictures in a row, so the first pictures after each change are expected misses.

Setup: the demo laptop (M5 MacBook Air, 16 GB), its built-in camera at 1280 × 720, OpenCV 5.1.0 on the CPU, cutoff 0.363 from `configs/app.yaml`, 2 December 2026, normal room light unless stated. The tested person pressed keys in the camera window to label each condition and to teach and forget.

## Results

Second round (the valid one). "Named" counts pictures with exactly one face, after teaching.

| Condition | Named | Taught person's lowest score | Median score |
|---|---|---|---|
| Front | 1,416 of 1,436 (98.6%) | 0.39 | 0.90 |
| Side view | 507 of 551 (92.0%) | 0.43 | 0.65 |
| Dim light | 600 of 607 (98.8%) | 0.45 | 0.65 |
| Far away (about 1 to 2 m) | 666 of 683 (97.5%) | 0.37 | 0.71 |

- **Teaching:** worked first time in both rounds.
- **Forget:** after forget, the face gallery and names were empty (0 rows, 0 names), and the team lead saw the face shown as "unknown" again.
- **Extra faces:** no picture in the second round had more than one face, so no wrong face could be named.
- **First round:** the front (1,439 of 1,486, 96.8%) and side view (307 of 334, 91.9%) results were similar. Its "dim light" rows are **not valid**, because the light was not dimmed. It also saw 2 faces in 108 pictures and 3 faces in 3 pictures, cause unknown; that round did not check whether those extra faces were named.

| Time for face work per picture | Median | 95th percentile |
|---|---|---|
| Nobody taught, 0 or 1 face (finding only) | 5 ms | 8 to 9 ms |
| Taught, 1 face (finding and one fingerprint) | 8 ms | 9 ms |
| Taught, 2 faces (first round) | 12 ms | 13 ms |
| YuNet finding, alone | 4 ms | 5 ms |
| SFace, one fingerprint | 4 ms | 5 ms |

## What this means

- The taught person's **lowest scores (0.37 to 0.39) were just above the cutoff (0.363)**, while the medians were 0.65 to 0.90. Raising the cutoff could make the app miss a taught person more often. Lowering it could name strangers. **Do not change it until someone who was never taught has been tested.**
- Face work is small next to the 250 ms a picture allows for 4 pictures a second. **The whole live pipeline, with the item detector and the phone camera, was not measured.**

## Not tested yet

- A person who was never taught, and two people in view at once (only one person was available).
- 5 faces at once.
- The full app: teaching through `POST /api/enrolments`, saving to the database, forget through the API, and the phone camera in the headset.
