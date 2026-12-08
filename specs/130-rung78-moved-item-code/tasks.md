# Tasks for task 130

> **In short.** Eight small groups, each test first (seen failing), then code. Codex (`gpt-6.2-sol`, high) writes the code; Claude reviews, re-runs the checks and commits. Groups 1–5 are what rungs 7 and 8 need to start; 6 and 7 can follow; 8 closes.

Test names follow the requirement tags. All tests use tiny generated folders and the stand-in backbone.

## 1. CORe50 lists (spec A)
- [x] T001 Tests `tests/unit/test_core50.py`: `test_data_no_leaks_core50_sessions` (draw is s3/s7/s10 test, check and teach drawn with seed 0, `sessions.json` equals the draw); `test_data_no_leaks_core50_lists` (generated 11-session folder → no picture in two of train/teach, check, test; test sessions only in `test.txt`; every 5th frame; 10 teach frames per object; refuses to overwrite); `core50_object` labels.
- [x] T002 `src/zen_glasses/data/core50.py`, `core50_object` in `data/splits.py` and `common.py`; write `splits/core50_v1/sessions.json`.

## 2. Gallery split key and moved-item check (spec C)
- [x] T003 Tests: `splits.gallery` is used for gallery scoring when present and today's behaviour stays without it; `extra_val` accepts `core50_object` lists and still refuses `test.txt`; `test_train_evaluate_moved_item` (scoring command on a fake run: file written, average correct, refuses test lists).
- [x] T004 `splits.gallery` in `common.py`, `train/frozen.py`, `evaluate/runs.py`; `src/zen_glasses/evaluate/moved_item.py`.

## 3. Rung 7 augment (spec E)
- [x] T005 Tests `tests/unit/test_augment.py` (extend): white-background picture gets a new background; non-white border left alone; mask only touches the border-connected white area; lamp gains in range and no channel above 1; same seed → same picture; missing background list with `background_p > 0` fails; config checks for the new params.
- [x] T006 `BackgroundSwap`, `LampCast` in `train/augment.py`; params in `common.py`; both shown in `train/augment_grid.py`.

## 4. Batches by session and configs (spec G)
- [x] T007 Tests: SOP-style crops give exactly the old batches for a fixed seed; multi-session crops give K different sessions when possible; `configs/rung7.yaml` and `configs/rung8.yaml` load and match the spec (extra_val, selection mean, init_from, gallery, no loso); fake rung 7 and 8 configs train end to end on generated data.
- [x] T008 `data/sampler.py`; `configs/rung7.yaml`, `configs/rung8.yaml`, `configs/fake_rung7.yaml`, `configs/fake_rung8.yaml`.

## 5. SageMaker (spec H)
- [x] T009 Tests in `tests/sagemaker/`: rung 7 and 8 configs accepted in the allowed modes, other `extra_val`/`init_from` still refused; code package carries the CORe50 train/teach/check lists and kept list, never `test.txt` or PODS; extra package refuses s3/s7/s10 pictures, `test.txt`, PODS and names outside the allowed prefixes; a rung 5/6 job request is unchanged without `extra-sha256`; the bootstrap extracts the extra package when given.
- [x] T010 `sagemaker/job.py`, `packages.py`, `launch.py`, `bootstrap.py`, `plan.py`.

## 6. Blend (spec D)
- [x] T011 Tests `tests/unit/test_blend.py`: a = 0 gives the original backbone, a = 1 the trained one, a = 0.5 the midpoint; head unchanged; LoRA merged equals the LoRA model's output; `blend.json` written; scoring command accepts a blend.
- [x] T012 `src/zen_glasses/export/blend.py`.

## 7. PODS and background filter (spec B, F)
- [x] T013 Tests: `test_data_no_leaks_pods` (generated parquet + JSON → only the 70 test objects, 3 teach pictures each, four query lists, stops on unexpected columns, no config accepts PODS lists); `test_data_public_sets_background_filter` (fake detectors: person → dropped, face → dropped, check error → dropped, model file fails its check → nothing kept; only list and counts written; contact sheets of 100; `--recount`).
- [x] T014 `src/zen_glasses/data/pods.py`, `src/zen_glasses/data/backgrounds.py`.

## 8. Documents and gate
- [x] T015 `docs/training-and-data.md` §4, §5 (2,000 photos, licences read, PODS layout); `docs/system.md` if it lists modules; a short `quickstart.md` in this folder with the commands in order (download yes → lists → filter → review → grid → blend and score rung 6 → build-extra → rung 7 → rung 8).
- [ ] T016 `node --check` not needed (no page scripts). Run `make check`, `make smoke`, `make security` (its own exit code); push; open the PR; do not merge.

## How it went (8 December 2026)

- **Who wrote what.** Codex wrote the tests of groups 1–4 (`tests/unit/test_core50.py` and additions to `test_config_check.py`, `test_head_camera.py`, `test_sampler.py`), then reached its usage limit. As the team lead allowed on 1 December, Claude wrote all the code and the other tests. Codex reviews Claude's code when it is available again, before anything is built on it.
- **Tests first?** Yes for groups 1–4, 6 and 7. In group 5 (SageMaker), Claude wrote the code first; its 36 test cases were then run against the commit before the change: 25 failed there, and the 11 that passed are refusals the old code already made (it refused every rung 7 and 8 job).
- **Changed from the plan.**
  - The fake twins `configs/fake_rung7.yaml` and `configs/fake_rung8.yaml` stay as they were, because other tests rely on their session shape. The new CORe50-shaped runs are tested in `tests/pipeline/test_rung78_moved_item.py` with generated data.
  - Codex's test expected a different seed-0 draw (check s8, teach s9). The draw follows the plan's rule (check from the other 8, then teach from the remaining 7, with `random.Random(0)`): check **s9**, teach **s11**. The test was corrected; nothing had been scored.
  - One new test of Codex's put `Crop` objects in a set (they cannot be hashed); it now compares picture paths.
  - Lamp temperatures must be at least 2,000 K in the config (below that the blue gain is zero).

## Codex review (8 December 2026, 10:55, read-only, `gpt-6.2-sol`)

Fixed:
- SageMaker rung 7 and 8 jobs would have stopped at the first record: the run record now accepts the extra package's hash.
- Recomputing SOP validation for a downloaded run (or its blend) now reads the SOP pictures on this laptop (`--sop-dir`) and checks the validation list against the run's record.
- The CORe50 reader refuses a test-session picture in any list not named `test.txt`, and linked pictures.
- The extra package accepts only the exact CORe50 layout (sessions 1–11 without 3, 7, 10; objects 1–50; PNG) and background pictures (JPEG or PNG).
- A SageMaker search may not tune the fixed augmentation settings; a rung 8 job needs rung 7's model in its extra package.
- The blend loads the original DINOv3 weights from the checked cache file only (the old way could reach the network), and they must match the run's recorded starting weights.
- The export threshold uses `splits.gallery`; background contact sheets are made before the list is written; augmentation refuses linked background photos.
- PODS refuses linked output files, writes lists only once, and stops if a query condition is missing for any object.
- A rung 5 or 6 config with an explicit `selection: val` is accepted again.
- The README's rung 8 text and the teaching/training overlap wording now match the code.

Not changed, with the reason:
- Rung 8 training records the SHA-256 of `splits/core50_v1/test.txt` in its run record, as every SOP rung does for `splits/sop_v1/test.txt`. It reads the list's text to fingerprint it, never its pictures; SageMaker runs skip it.
- The final-scoring command and the exported app gallery do not yet use `splits.gallery`: final scoring of CORe50 and PODS is a later task.
- The search log names the trial score `recall_at_1` even when it is the average (`selection: mean`); a label only.
- PODS lists placed elsewhere and pointed at the PODS folder with another label rule: configs accept no PODS label rule, so this needs a hand-made config; not guarded further.

## Second Codex review (8 December 2026, after 11:37, read-only, on `2be149c`)

Codex confirmed: the seed-0 draw (check s9, teach s11, test s3/s7/s10), the blend maths and file-only DINOv3 load, the LoRA merge formula, the background mask, probabilities and lamp gains, the person and face filter's drop-on-failure, unchanged rung 5/6 requests, and the first review's run-record and `selection: val` fixes.

Fixed:
- A config may not use the test list as its `train`, `gallery` or `val` (before, only search and `extra_val` were guarded).
- CORe50 lists named `train/teach/check/test.txt` may hold only their own sessions from the seed-0 draw; hard-linked pictures are refused too; the moved-item command requires the gallery from the teaching session and queries from the check session.
- Rung 8 refuses leave-one-session-out as well as product folds.
- No search, local or on SageMaker, may tune augmentation settings ("not searched", §2.4).
- Rung 7's product folds report SOP validation only (§3.2), without the moved-item check.
- CORe50 lists now leave out any chosen picture where YuNet finds a face or whose check fails (§4 says such pictures are removed); counts go to `face_check.json`.
- The background edge share counts each border pixel once; the LoRA merge keeps the layer's precision; stale and imprecise document lines fixed.

Not changed, with the reason:
- Planted files (a test picture committed under `src/` or `configs/`, a PODS picture renamed into `datasets/backgrounds/`): this needs someone to commit or hand-place data on purpose; `tests/test_repo_hygiene.py` already blocks pictures in git, the backgrounds are reviewed by hand, and every package archive is bound by its SHA-256 to the manifest the team lead approves.
- Binding `kept.txt` to photo hashes: same reason (photos replaced by hand after the review); a follow-up if wanted.
- A local (non-SageMaker) rung 6 run records no starting-weights hash, so its blend cannot compare one; rung 6 runs come from SageMaker, which records it.
- Rung 8's SOP `extra_val` list hash is not recorded; rung 8's SOP number comes from its own `scores.json`, not a recomputation.
- Saved scores are rounded to 4 decimals; different Recall@1 values on SOP validation differ by more than that, so rounding cannot change a winner.
- PODS output folder as a link, and the face check on CORe50 test-session pictures (it only looks for faces, it scores nothing).
