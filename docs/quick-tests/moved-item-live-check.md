# Quick test "Moved-item live check"

> **In short.** This check measures whether the two app fixes of task 315 help the app find a taught item after it moves: teaching again in a new place (more views), and a cutoff chosen from our own camera pictures. Teach on a desk, find in another room, and compare four rows per model. **The live numbers are not measured yet:** recording the three places needs the team lead at the camera. The tools are built and tested, and the cost in speed was measured: none that matters.
>
> **Who reads it:** the team lead, before choosing the demo's item cutoff, and when rungs 6 to 8 are measured on the same check.

## How it is measured

The steps are in the [task 315 quickstart](../../specs/315-moved-item-app-fixes/quickstart.md).

1. `scripts/moved_item_record.py` saves labelled item close-ups, cut the same way teaching cuts them, into the git-ignored `datasets/moved_item_live/<date>/`: `teach` (desk, 10 per item), `teach_again` (second place, 10 per item), `calibrate` (second place, 30 per item and 30 untaught) and `find` (another room, 30 per item and 30 untaught). Objects only; a close-up with a person in it is deleted.
2. `python -m zen_glasses.evaluate.camera_cutoff` chooses the camera cutoff with the packaging rule (best F1 with at least 95% of names right), with a gallery from `teach` and pictures from `calibrate`. It never reads `find`.
3. `python -m zen_glasses.evaluate.moved_item_live` scores the `find` pictures once per model, in four rows: **before** (desk views, package cutoff), **views only** (desk and second-place views, package cutoff), **cutoff only** (desk views, camera cutoff) and **after** (both). Each picture is scored on its own; the app's "3 matching pictures in a row" rule is not applied, so live wrong names would be rarer than shown.

Models: our rung 5 triplet package (trained by us; package cutoff 0.675) and the frozen DINOv3 (pretrained; package cutoff 0.827).

## Results

**Not measured yet.** The table is filled from `results/moved_item_live_<date>.csv` after the recording.

| Model | Row | Cutoff | Recall@1 (95% CI) | Named right | Named wrong | Not named | Untaught named |
|---|---|---|---|---|---|---|---|
| Rung 5 triplet (trained by us) | before | 0.675 | — | — | — | — | — |
| | views only | 0.675 | — | — | — | — | — |
| | cutoff only | — | — | — | — | — | — |
| | after | — | — | — | — | — | — |
| DINOv3 frozen (pretrained) | before | 0.827 | — | — | — | — | — |
| | views only | 0.827 | — | — | — | — | — |
| | cutoff only | — | — | — | — | — | — |
| | after | — | — | — | — | — | — |

## Speed (measured 6 December 2026)

More views make each gallery search compare with more fingerprints. Measured on the M5 MacBook Air with 10 items and 2,000 random searches (other work was running; load about 3):

| Fingerprint size | 10 views per item | 50 views per item |
|---|---|---|
| 128 (ours) | median 8.5 µs | median 9.9 µs |
| 384 (DINOv3 frozen) | median 9.0 µs | median 9.7 µs |

That is about 1.4 µs more per object per picture, against about 65 ms for a whole picture in the 2 December live check. The live view target (4 pictures a second or more) is not affected.

## What was checked without a camera

A dry run of all three commands on a copy of the `dinov3-frozen` package, with generated coloured shapes as pictures: the cutoff was chosen and written, `package_threshold` was kept, the four rows were written, `--reset` restored 0.827, and the app's package loader read each value. The generated pictures say nothing about accuracy, so no numbers from them are reported.

## Not tested yet

- The live recording and its four rows (above).
- The phone in the headset (this check uses the laptop camera).
- CORe50: the hook is built and tested on a tiny generated folder; the dataset needs its own approval to download.
