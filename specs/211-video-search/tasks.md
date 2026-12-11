# Tasks: Video search

**Input**: [spec.md](spec.md) and [plan.md](plan.md)

## In short

There are 14 steps. **NOW** steps can start when the steps they need are done ([order](#dependencies--execution-order)). **306** steps also need task 306's **reviewed branch**.

| Can start | Steps |
|---|---|
| **NOW** | T001–T008 |
| **306** | T009–T014, in order, with one owner |

**Rules:**
- Write the tests first, see them fail, then write the code. Never weaken or skip a test.
- Use synthetic data, temporary folders and fake models, without internet. Use events and fake clocks, not fixed waits. Only T014 uses real models and videos.
- Change only the files in the [plan](plan.md#project-structure). **Steps that change the same file run one at a time.** `[P]` steps can run together when ready. `[US1]` means Story 1.
- Codex does not commit, push or merge. **Nothing merges during the rung 5 freeze, or before the `RULES.md:19` update.**

## Phase 1: Setup

- [x] T001 **NOW.** In `tests/video/test_video_imports.py`, test each `zen_glasses.video` module in a new Python process. It must not import `api`, training modules, `video_memory`, Ultralytics or CLIP (`test_reliable_demo_twice_video_imports_no_training_modules`). Then create `src/zen_glasses/video/__init__.py`. Run this test after each new module.

## Phase 2: First parts

- [x] T002 [P] [US1] **NOW.** In `tests/video/test_video_uploads.py`, test short, fake and mismatched file starts, including AVI, HEIC, AVIF, M4A and a playlist (`test_security_upload_checks_accepts_only_mp4_and_mov_starts`). Then add only the byte check to `src/zen_glasses/video/uploads.py`. Allow the `ftyp` types `qt  ` (MOV), and `isom`, `iso2`–`iso6`, `mp41`, `mp42`, `avc1` and `M4V ` (MP4). **Save nothing.**
- [x] T003 [P] [US2] **NOW.** In `tests/video/test_video_search.py`, use fake frames. At 30 frames per second, 120 seconds gives exactly 480 pictures, one in each quarter second (`test_video_last_seen_picks_four_pictures_a_second`). Test early endings, and late or over-12-megapixel frames, even if not kept. Then update `src/zen_glasses/video/search.py`. **Do not open a file.**
- [x] T004 [US2] **NOW.** In the same test file, pass in a fake pipeline. Test confirmation on the third match, a miss, small copies and nearby items (`test_mine_name_only_if_sure_video_uses_confirmed_items`). An unmatched object gets no record or picture (`test_faces_strangers_unknown_video_keeps_no_unmatched_picture`). Then add recognition to `src/zen_glasses/video/search.py`. Do not start a thread or process. **Return one result for each picture that has confirmed items:** the video time, a picture copy, and all the confirmed items in that picture.

## Phase 3: Finish the video code

- [x] T005 [P] [US1] **NOW.** In `tests/video/test_video_search.py`, test opening MP4 and MOV clips. Refuse a renamed AVI, a broken file, a wrong frame rate and a clip over 2 minutes (`test_security_upload_checks_checks_video_details`). Then add safe opening to `src/zen_glasses/video/search.py`.
- [x] T006 [P] [US1] **NOW.** In `tests/video/test_video_uploads.py`, with a small test limit, test a file exactly at it and 1 byte over (`test_security_upload_checks_counts_received_bytes`). Test disconnects, the 1-hour limit, deletion and start-up clean-up (`test_privacy_no_video_stored_deletes_uploads`). A slow save must not block other messages (`test_speed_4_fps_slow_save_does_not_block_messages`). Then finish `src/zen_glasses/video/uploads.py`.
- [x] T007 [P] [US3] **NOW.** In `tests/video/test_video_models.py`, test separate models and tracks, the copied fingerprints and the CPU object model (`test_mine_name_only_if_sure_video_has_its_own_tracks`). Test that video fingerprints one crop at a time, and that neither side waits for the word guard (`test_speed_4_fps_video_does_not_hold_live_resources`). Then create `src/zen_glasses/video/models.py`. Do not connect it yet.
- [x] T008 [US2] **NOW.** In `tests/video/test_video_jobs.py`, use fake records. Test one video at a time, progress, and each item's last picture (`test_video_last_seen_keeps_each_items_last_picture`). Test the pause while the headset is in use (`test_speed_4_fps_live_use_pauses_video`). Success and failure both delete the video. Success deletes it before saving results (`test_privacy_no_video_stored_deletes_video_before_saving`). After a stop, the 1-hour limit or a failed deletion, nothing is saved. If the thread does not end, the stop fails, and uploads stay blocked (`test_reliable_demo_twice_failed_stop_blocks_uploads`). Then create `src/zen_glasses/video/jobs.py`.

## Phase 4: Save results

- [x] T009 [US2] **306.** In `tests/memory/test_video_store.py`, test database upgrades, and that results are saved together or not at all (`test_reliable_demo_twice_video_results_are_all_or_none`). Answers use only their own video, and still work after a restart (`test_video_last_seen_answers_after_restart`). Unfinished jobs become `failed`. Data over 7 days old is deleted (`test_privacy_no_video_stored_cleans_up_video_data`). Then update `src/zen_glasses/memory/database.py` and `src/zen_glasses/memory/store.py`. In `tests/memory/test_database.py`, change only the expected version numbers.
- [x] T010 [US4] **306.** In the same new test file, test that video and live sightings do not change each other's "last seen" or 10-second rule. The sightings list marks video sightings (`test_where_last_seen_ignores_video`, `test_where_log_sightings_marks_video`). Then update `src/zen_glasses/memory/store.py`. All existing memory tests must pass.

## Phase 5: Connect the app

- [x] T011 [US3] **306.** In `tests/api/test_videos_live.py`, hold the video thread in the middle of a picture. 3 live pictures get answers, and the third confirms the item (`test_speed_4_fps_live_view_answers_during_video`). After start-up, the first picture finishes while `_LOAD_LOCK` is held. If video has the word guard, teaching returns 409 (`test_speed_4_fps_video_loading_does_not_block_live`). Reminders do not fire (`test_remind_fire_ignores_video`). Start-up deletes leftovers even without models. Shutdown stops video before memory closes (`test_privacy_no_video_stored_start_and_shutdown`). Then update `src/zen_glasses/api/app.py`, `src/zen_glasses/api/live.py` and `src/zen_glasses/enrolment/items.py`.
- [x] T012 [US2] **306.** In `tests/api/test_videos.py`, test pairing before the body is read (`test_security_pairing_code_protects_video`). Test the main errors. Upload a synthetic video, check its progress and ask for the answer (`test_video_last_seen_upload_to_answer`). Then create `src/zen_glasses/api/videos.py`, and connect it in `src/zen_glasses/api/app.py`.

## Phase 6: Forget

- [x] T013 [US5] **306.** The task 306 files are `src/zen_glasses/api/app.py`, `src/zen_glasses/api/forget.py` and `src/zen_glasses/api/live_forget.py`. In `tests/api/test_videos_forget.py`, forget an item during its search. Check that video stops first, all the item's data is gone, and a stopped search cannot add it again (`test_forget_delete_all_includes_video`). If video cannot stop, forget changes nothing and reports an error. "Forget everything" removes all video data (`test_forget_by_name_everything_includes_video`). Afterwards, uploads work and live search words are up to date. Then connect `src/zen_glasses/video/jobs.py` to 306's files. If they do not fit, stop and report it.

## Phase 7: Measure and finish

- [ ] T014 **306.** On the demo laptop, use the presenter's own MP4 and MOV videos, without people. Keep them out of git. Measure the plan's speed targets before and after, and how long a search takes. Run live recognition and video together. Check that CPU fingerprints give the same matches. **Never make up results.** If a target is missed, stop and ask. Update `docs/system.md`, `docs/requirements.md`, `docs/README.md` and line 117 of `docs/implementation-plan.md`. Run `make check`, `make smoke` and `make security`. Ask a different AI model to review the branch. Follow the plan's pull request rules.

## Dependencies & Execution Order

```text
T001 → T002 → T006
T001 → T003 → T004 → T005
T001 → T007
T004 + T005 + T006 + T007 → T008
T008 + 306's reviewed branch → T009 → T010 → T011 → T012 → T013 → T014
```

All five stories must work before merging.
