# Implementation Plan: Video search

**Branch**: `task/211-video-search` | **Date**: 2026-12-01 | **Spec**: [spec.md](spec.md)

## In short

One background thread searches one video at a time with its own pipeline. It deletes the video, then saves all the results together. **306** means task 306's reviewed branch.

## Technical Context and Constitution Check

- Python 3.12 on the M5 demo laptop. **No new packages and no training changes.**
- Tests come first. The [decisions](spec.md#decisions) are recorded. The `RULES.md:19` update must merge first.

## Design

### Upload and read

The request body is the video. Do not use `UploadFile`: it needs `python-multipart`, which comes only through Streamlit (`uv.lock:1873`).

Check the first 12 bytes with `has_video_header()`. Count every byte, up to 200 × 1024 × 1024, and save to `data/videos/<random ID>.mp4`. Use worker threads for files. The upload and search get 1 hour in total. While searching, check this between frames and while paused. Delete leftovers at start-up.

Before opening a video, set `OPENCV_FFMPEG_CAPTURE_OPTIONS` to `input_format;mov|protocol_whitelist;file`. Then open it **once** with `cv2.VideoCapture(path, cv2.CAP_FFMPEG)`. Check the video and read its frames from that same capture, then always close it. In a quick check, OpenCV opened an AVI when we did not name a reader. Allow 1–240 frames per second, at most 2 minutes and 12 megapixels. The duration and frame rate must be finite numbers above 0. Each frame time must be finite, 0 or more, and later than the one before. Read at most 28,800 frames (120 s × 240 fps).

Read every frame from that capture, with times of frame number ÷ frame rate. **Do not use `iter_video_frames` here:** it opens the file again with OpenCV's default reader (`perception/detect.py:127-129`), so the check would not cover the frames. Pass the frames to `sample_frames()`, which picks 4 per second and checks their size and time. Read to the end, so it can also find an early ending. The search fails if more than 1 second is missing at the end, or if there are no frames. A frame at 2 minutes (120 seconds) or later also fails, even if the file says it is shorter. A changing frame rate can make times slightly wrong.

`recognize_frames()` returns **one result for each picture that has confirmed items**. It has the video time, a copy of the picture (640 px at most) and all the confirmed items in it. Keep the latest result for each item. Its other items are the nearby ones.

### Keep the live view working

Video has its own detector and object models. Each search puts them in a new pipeline, with fingerprints copied from the store. It keeps the same model throughout.

- **Shared work:** both threads use `PICTURE_THREADS` (`src/zen_glasses/common.py:553`). Fingerprint one video crop at a time, so video uses only one. Run its object model on the CPU, because live recognition uses the graphics chip.
- **Start-up:** loading models and changing search words take `_LOAD_LOCK` (`src/zen_glasses/perception/detect.py:40` and `:77`). Normal pictures do not. Before any connections, load the video models and set their words. Then run a blank picture through the live pipeline and reset its tracks, so the first real picture does not change words.
- **Teaching:** use one **word guard** lock that live pictures never take. Video takes it, then changes words only if teaching is not starting, active or cleaning up. Otherwise, it tries later. Teaching tries it **without waiting** and returns 409 if video has it. Otherwise, teaching keeps it until it is active or its failed start begins clean-up.
- **Headset in use:** start a video picture only if no live picture is being processed and none arrived in the last 2 seconds. One already started may finish.

### Save and answer

The order is: stop reading → delete the video → save all the results in one transaction. If deletion fails, save nothing and block uploads until it works.

- Save results and job records on the memory worker. Otherwise, forget's file clean-up could delete a new picture before its row is saved. Load search words **outside** that worker, because live sightings are skipped while it is busy.
- If a save reports an error, check whether it worked before deleting snapshots, as `save_examples()` does.
- Give each item one sighting, with `seen_at` and `video_offset`. Live "last seen" and its 10-second rule ignore video sessions.
- `video_job` (`docs/system.md:423`) stores the ID, session, file name, status, progress and creation time. Use `ON DELETE SET NULL` for its session, or start-up clean-up will fail. Choose its migration number only after 306.
- At start-up, unfinished jobs become `failed`. Video data over 7 days old is deleted.
- Use the three paired requests in `docs/system.md:139`, and the existing error codes. An upload returns 202. Its status is `queued`, `processing`, `done` or `failed`. 409 means another video is running, no items are taught or the search is not done.

### Stop and forget

Stopping blocks new uploads, ends the current work and waits for a short time. It succeeds only if the thread has ended and the video is gone. After a failed stop, uploads stay blocked until restart. Shutdown stops video before memory closes.

Forget stops video first. If that fails, it changes nothing and reports an error. Otherwise, it deletes the data, updates the live search words, and then allows uploads again, even if this fails. Run this in a worker thread. If 306 cannot do this, stop and report it.

T013 changes these task 306 files: `src/zen_glasses/api/app.py`, `src/zen_glasses/api/forget.py` and `src/zen_glasses/api/live_forget.py`.

## Rules touched

**Privacy (`RULES.md` section 2):**

- **Strangers stay unknown:** faces are ignored.
- **Forget means forget:** video stops first (T013).
- **Cloud on request:** nothing is sent.
- **Store little:** delete the video, and save one snapshot per item.
- **Nothing personal or secret in git:** test videos are synthetic and temporary.
- **Downloads and licences:** existing checksum checks and no new package.
- **Commands are data:** none. There are no commands.
- **Second review:** each branch needs local checks and a review by a different AI model. The pull request says **no teammate reviewed it**. Because this changes forget, the coordinator asks the team lead about the missing teammate reviews before merging.

**Experiments (section 3):** none, because nothing is trained or scored.

**Speed (section 4):** `speed-4-fps` (4 pictures per second, under 400 ms and 6 GB), `speed-reminder` (under 1.5 seconds), teaching without retraining, and start-up in under 60 seconds (`reliable-demo-twice`). **Not measured yet;** T014 measures before and after. Command, ask and training times: none, because they are not built or do not change.

## Project Structure

```text
src/zen_glasses/video/{__init__,uploads,search,models,jobs}.py
src/zen_glasses/api/videos.py                         # needs 306
src/zen_glasses/api/live_video.py                     # T011: start-up, search preparation and saving
tests/video/, tests/api/test_videos*.py, tests/memory/test_video_store.py
```

**Shared files need 306, and one owner changes them in order:** `memory/{database,store}.py`, `api/{app,live}.py`, `enrolment/items.py`, 306's forget code, `tests/memory/test_database.py` (only expected version numbers), `tests/api/test_live_forget.py` (its full test also checks the new `video_job` table) and shared documents. They also connect `video/jobs.py` to forget.

Do not change `perception/`, training files, `pyproject.toml` or `uv.lock`. Do not use `perception/video_memory.py` or the starter code (`docs/implementation-plan.md:1908-1955`), because it uses the live pipeline.
