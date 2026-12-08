# Task 130: Code for rungs 7 and 8 (training for moved items)

> **In short.** Decision 24 (training for moved items) changed rungs 6, 7 and 8. This task builds what they need to run by Friday 11 December 2026: CORe50 and PODS lists, the moved-item check, the weight blend for rung 6 (WiSE-FT), the background swap and lamp colours for rung 7, the background filter, the rung 7 and 8 configs, and SageMaker support for both rungs. No dataset or model is downloaded here; tests use tiny generated folders.

Requirements: `data-public-sets`, `data-no-leaks`, `train-ladder`, `train-evaluate` ([requirements](../../docs/requirements.md)). Decision 24 and Decision 11 in [design](../../docs/design.md#decisions). Details: [training and data](../../docs/training-and-data.md) §2.2, §2.4, §3.2, §4, §5.

## Who uses it

The team lead, to (1) choose rung 6's winner and its blend on the laptop, (2) start rungs 7 and 8 on SageMaker, and (3) later score the final models. Nobody else sees it.

## What it must do

### A. CORe50 lists (`splits/core50_v1/`)
1. A committed file records the session draw: sessions 3, 7 and 10 are **test**; from the other 8, one **check session** is drawn with seed 0; the other 7 are **training**; one of those 7, also drawn with seed 0, is the **teaching session**. The draw is made and committed before any score.
2. After the download, one command writes the picture lists from the folders: `train` (7 sessions), `teach` (the gallery: a fixed set of pictures per object from the teaching session), `check` (the queries: the check session), and `test` (sessions 3, 7, 10). A label is the object folder (`o1`…`o50`). Pictures are 128 px and are resized to 224 like every other picture.
3. A test proves that the three groups `train` + `teach`, `check` and `test` share no picture, the test sessions appear only in `test`, and the check session appears only in `check`. (The teaching session is also a training session on purpose: rung 8 learns the taught objects, as the wearer would. `train` keeps every 5th frame of it, so some gallery pictures are also training pictures.)

### B. PODS lists (`splits/pods_v1/`)
4. After the download, one command writes, for the 70 test objects only, the 3 teaching pictures per object and the queries of each of the four splits `in_distribution`, `pose`, `distractors`, `pose_and_distractors`. The 30 validation objects are never listed. PODS is test only: no training, search or choice may read it, and a test proves that.

### C. Moved-item check
5. Score: the gallery is the `teach` list (all 50 objects), the queries are the `check` list, the score is Recall@1 (Recall@5 and MAP@R too, with the object interval of §8).
6. Rung 7 uses it as its second validation set (`extra_val`, `selection: mean`): every epoch and every search trial picks by the average of SOP validation and moved-item Recall@1.
7. One command scores a finished run on the laptop and writes the moved-item scores, the run's SOP validation Recall@1 and their average to a file next to the run. This is how rung 6's winner is chosen after its runs.

### D. Weight blend (WiSE-FT, rung 6)
8. One command makes blended models from a finished run: backbone = (1 − a) × original DINOv3 + a × trained backbone, for a = 0.25, 0.5 and 0.75; the trained head is kept. A LoRA run is merged into its backbone first. Each blend can be scored by the command in item 7 (it then also scores SOP validation, since a blend has no training record). Blending never reads test data.

### E. Rung 7 augmentations (in the existing head-camera augment)
9. **Background swap**, p = 0.5: only when at least 90% of the picture's border is near-white. The background is the near-white area joined to the border; it is replaced by a random kept room photo.
10. **Lamp colour cast**, p = 0.5: red, green and blue are scaled as under a lamp of 2,700–6,500 K.
11. These are starting values in the config. The team lead may change them once after looking at the augmentation grid; they are not searched.
12. Tests: a white-background picture gets a new background; a picture without a white border is left alone; the colour gains stay in their range.

### F. Background filter (laptop only)
13. A script goes through the downloaded room photos (an ARKitScenes sample and a Hypersim subset, about 2,000 in total). It drops a photo if YOLO-World finds a person or YuNet finds a face, and also if either check fails to run. Both models are already on disk. It saves only the kept file list and the counts, and makes contact sheets of 100 small pictures so the team lead can remove any photo with a person, face, reflection or personal screen by hand.

### G. Configs
14. `configs/rung7.yaml`: SOP training with the head-camera augment plus items 9–10, and the moved-item check as `extra_val` with `selection: mean`.
15. `configs/rung8.yaml`: starts from rung 7's winner (`init_from`), trains on the 7 CORe50 training sessions with a lower learning rate, validates on the moved-item check, keeps SOP validation as `extra_val` with `selection: mean`. Each object's pictures in a batch come from different sessions where possible, so the matching pairs are the same object in two places. No leave-one-session-out.

### H. SageMaker
16. The job accepts the rung 7 and rung 8 configs, with `extra_val` and `init_from`.
17. The upload holds only SOP training and validation pictures, CORe50's training lists and check session, the kept backgrounds, and (for rung 8) rung 7's winner checkpoint. CORe50's test sessions and PODS are never packaged or uploaded; a test proves the packager refuses them.

## Not in this task

- Downloading CORe50, PODS, ARKitScenes, Hypersim (each needs the team lead's own yes) and uploading anything.
- Scoring the final models on CORe50's test sessions and PODS (a later task, before the report).
- Changing rung 5 or rung 6 jobs, or merging any `src/` change into `main` before the team lead says rung 5 and rung 6 packaging are done.

## Rules touched

- **Experiments:** splits drawn with seed 0 and committed before any score; test sessions and PODS never read by training, search, choice or upload; the moved-item check is validation only; rung 7 and 8 values fixed before their runs.
- **Privacy:** background photos with a person or face are removed before use and before upload; only the kept list and counts are saved; no pictures in git.
- **Speed targets:** "One ladder rung trains in under 3 hours": the moved-item check adds scoring each epoch. Not measured yet.

## Open questions for the team lead (recommended answer first)

1. **How many CORe50 pictures?** Each object has about 300 near-identical frames per session. Recommended: the gallery keeps 10 evenly spaced frames per object (like teaching about 10 pictures); `train` and `check` keep every 5th frame (about 60 per object per session). This keeps the upload near 0.5 GB and each check under a minute. Alternative: keep every frame (about 2 GB, slower checks).
2. **How do the new pictures reach SageMaker?** Recommended: a second picture package (CORe50, backgrounds, rung 7's checkpoint) next to the SOP package already uploaded, so SOP is not uploaded again and the rung 5 and 6 package stays exactly as it is. Alternative: one new package with everything.
3. **PODS now or later?** PODS is a final test only, and its exact file layout can only be checked once it is downloaded. Recommended: build its reader now from its published dataset card, with a clear stop if the files differ, and test it on a tiny generated copy. Alternative: move it to the later final-scoring task.

Documents changed in this pull request (already decided, not a question): §4 of training and data says about 2,000 background photos in total instead of 10,000 ARKitScenes frames; CORe50's CC BY 4.0 licence was read on its official page.

## Answers (team lead, 8 December 2026, before any code)

1. 10 gallery frames per object; every 5th frame for `train`, `check` and `test`.
2. A second picture package next to the SOP package already uploaded.
3. Build the PODS reader now, from its dataset card, with a clear stop if the files differ.

The team lead saw the spec, plan and tasks and said Codex may start.
