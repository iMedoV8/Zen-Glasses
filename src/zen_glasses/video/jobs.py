"""Run one temporary video upload or search at a time."""

from __future__ import annotations

import asyncio
import logging
from collections.abc import AsyncIterable, Callable, Iterable, Iterator
from concurrent.futures import Future
from dataclasses import dataclass, field, replace
from datetime import UTC, datetime
from pathlib import Path
from threading import Condition, Event, Thread
from time import monotonic
from typing import TYPE_CHECKING, Literal
from uuid import uuid4

from zen_glasses.video.search import VideoPicture, open_video, recognize_frames
from zen_glasses.video.uploads import (
    VIDEO_TIMEOUT,
    UploadCleanupError,
    _file_action,
    delete_upload,
    save_upload,
)

if TYPE_CHECKING:
    from contextlib import AbstractContextManager

    import numpy as np

    from zen_glasses.perception.pipeline import PerceptionPipeline

    Frames = Iterable[tuple[float, np.ndarray]]

logger = logging.getLogger(__name__)
LIVE_IDLE_SECONDS = 2
WORDS_RETRY_SECONDS = 0.1


class VideoBusy(RuntimeError):
    """An upload or search is active, or uploads have been blocked."""


class _VideoStopped(Exception):
    """The current search was asked to stop."""


@dataclass(frozen=True)
class VideoJob:
    id: str
    status: Literal["queued", "processing", "done", "failed"] = "queued"
    pictures_done: int = 0


@dataclass
class _Run:
    job: VideoJob
    deadline: float
    loop: asyncio.AbstractEventLoop
    upload: asyncio.Task | None
    worker: Thread | None = None
    record_created: bool = False
    failure_record_queued: bool = False
    stopped: Event = field(default_factory=Event)
    done: Event = field(default_factory=Event)


class VideoJobs:
    def __init__(
        self,
        directory: Path,
        try_pipeline: Callable[[], PerceptionPipeline | None],
        save_results: Callable[[str, datetime, str, dict[int, VideoPicture]], None] | None = None,
        *,
        save_results_checked: Callable[
            [str, datetime, str, dict[int, VideoPicture], Callable[[], None]], None
        ]
        | None = None,
        create_job: Callable[[str, str], None] | None = None,
        finish_job: Callable[[str], Future[None]] | None = None,
        open_frames: Callable[..., AbstractContextManager[Frames]] = open_video,
        clock: Callable[[], float] = monotonic,
    ):
        if save_results is None and save_results_checked is None:
            raise TypeError("Video jobs need a callback to save results.")
        self._directory = directory
        self._try_pipeline = try_pipeline
        self._save_results = save_results
        self._save_results_checked = save_results_checked
        self._create_job = create_job
        self._finish_job = finish_job
        self._open_frames = open_frames
        self._clock = clock
        self._changed = Condition()
        self._run: _Run | None = None
        self._paused = False
        self._closing = False
        self._stop_failed = False
        self._cleanup_failed = False
        self._live_picture: object | None = None
        self._last_live = float("-inf")

    async def upload(self, body: AsyncIterable[bytes], content_type: str | None) -> VideoJob:
        """Reserve the slot before consuming the body and hand it to the search thread."""
        with self._changed:
            if (
                self._paused
                or self._closing
                or self._cleanup_failed
                or (self._run is not None and not self._run.done.is_set())
            ):
                raise VideoBusy("Video uploads are busy or blocked.")
            queued = VideoJob(uuid4().hex)
            run = _Run(
                queued, self._clock() + VIDEO_TIMEOUT, asyncio.get_running_loop(), asyncio.current_task()
            )
            self._run = run

        path = None
        try:
            file_name = f"{queued.id}.mp4"
            if self._create_job is not None:
                await _file_action(self._create_job, queued.id, file_name)
                with self._changed:
                    run.record_created = True
            self._check(run)
            path = await save_upload(
                body,
                content_type,
                self._directory,
                file_name=file_name,
                deadline=run.deadline,
                clock=self._clock,
            )
            seen_at = datetime.now(UTC)
            with self._changed:
                self._check(run)
                worker = Thread(
                    target=self._search, args=(run, path, seen_at), name="video-search", daemon=True
                )
                worker.start()
                run.worker = worker
                run.upload = None
            return queued
        except BaseException as error:
            try:
                if path is not None:
                    await _file_action(self._remove_video, path)
            except BaseException as cleanup_error:
                await _file_action(self._finish, run, cleanup_error)
                raise
            await _file_action(self._finish, run, error)
            raise

    def status(self, job_id: str) -> VideoJob | None:
        with self._changed:
            run = self._run
            return run.job if run is not None and run.job.id == job_id else None

    def wait(self, job_id: str, timeout: float) -> bool:
        with self._changed:
            run = self._run
        return run is not None and run.job.id == job_id and run.done.wait(timeout)

    def begin_live_picture(self, arrived_at: float | None = None) -> object:
        token = object()
        with self._changed:
            self._live_picture = token
            self._last_live = max(self._last_live, self._clock() if arrived_at is None else arrived_at)
            self._changed.notify_all()
        return token

    def end_live_picture(self, token: object) -> None:
        with self._changed:
            if self._live_picture is token:
                self._live_picture = None
            self._changed.notify_all()

    def stop(self, timeout: float) -> bool:
        """Block new uploads and wait a limited time for the current work and cleanup."""
        with self._changed:
            self._paused = True
            run = self._run
            if run is not None:
                run.stopped.set()
                if run.upload is not None:
                    run.loop.call_soon_threadsafe(self._cancel_upload, run)
            worker = run.worker if run is not None else None
            self._changed.notify_all()

        if worker is not None:
            worker.join(timeout)
            ended = not worker.is_alive()
        else:
            ended = run is None or run.done.wait(timeout)
        with self._changed:
            self._stop_failed |= not ended or self._cleanup_failed
            stopped = not self._stop_failed
            record_failure = not ended and run is not None and run.record_created
        if record_failure:
            # A stalled reader may never get to _finish. Queue the record without extending the stop.
            self._record_failure(run, wait=False)
        return stopped

    @staticmethod
    def _cancel_upload(run: _Run) -> None:
        if run.upload is not None:
            run.upload.cancel()

    def resume_uploads(self) -> bool:
        with self._changed:
            if self._closing or self._stop_failed or self._cleanup_failed:
                return False
            self._paused = False
            return True

    def close_uploads(self) -> None:
        """Keep uploads closed even if a forget finishes during shutdown."""
        with self._changed:
            self._closing = True

    def block_uploads_after_failed_stop(self) -> None:
        with self._changed:
            self._paused = True
            self._stop_failed = True

    def _check(self, run: _Run) -> float:
        if run.stopped.is_set():
            raise _VideoStopped
        now = self._clock()
        if now >= run.deadline:
            raise TimeoutError("Video search timed out.")
        return now

    def _pipeline(self, run: _Run) -> PerceptionPipeline:
        while True:
            self._check(run)
            pipeline = self._try_pipeline()
            if pipeline is not None:
                return pipeline
            with self._changed:
                now = self._check(run)
                self._changed.wait(min(WORDS_RETRY_SECONDS, run.deadline - now))

    def _wait_for_live(self, run: _Run) -> None:
        with self._changed:
            while True:
                now = self._check(run)
                cooldown = self._last_live + LIVE_IDLE_SECONDS - now
                if self._live_picture is None and cooldown <= 0:
                    return
                delay = run.deadline - now
                if self._live_picture is None:
                    delay = min(delay, cooldown)
                self._changed.wait(delay)

    def _chosen_frames(self, run: _Run, frames: Frames) -> Iterator[tuple[float, np.ndarray]]:
        for timed_frame in frames:
            self._wait_for_live(run)
            yield timed_frame
            with self._changed:
                run.job = replace(run.job, pictures_done=run.job.pictures_done + 1)

    @staticmethod
    def _remove_video(path: Path) -> None:
        try:
            delete_upload(path)
        except OSError:
            raise UploadCleanupError("Could not remove temporary video.") from None

    def _search(self, run: _Run, path: Path, seen_at: datetime) -> None:
        try:
            try:
                with self._changed:
                    run.job = replace(run.job, status="processing")
                pipeline = self._pipeline(run)
                model = pipeline.models[pipeline.active_slot].name
                latest = {}
                with self._open_frames(path, before_read=lambda: self._wait_for_live(run)) as frames:
                    for picture in recognize_frames(self._chosen_frames(run, frames), pipeline):
                        for item in picture.items:
                            latest[item.entity_id] = picture
            finally:
                self._remove_video(path)
            self._check(run)
            if self._save_results_checked is not None:

                def check_running() -> None:
                    self._check(run)

                self._save_results_checked(run.job.id, seen_at, model, latest, check_running)
            elif self._save_results is not None:
                self._save_results(run.job.id, seen_at, model, latest)
        except Exception as error:
            self._finish(run, error)
        else:
            self._finish(run)

    def _finish(self, run: _Run, error: BaseException | None = None) -> None:
        if error is not None:
            logger.warning("Video work failed: %s", type(error).__name__)
            self._record_failure(run, wait=True)
        with self._changed:
            self._cleanup_failed |= isinstance(error, UploadCleanupError)
            run.job = replace(run.job, status="failed" if error is not None else "done")
            run.upload = None
            run.done.set()

    def _record_failure(self, run: _Run, *, wait: bool) -> None:
        if self._finish_job is None:
            return
        with self._changed:
            if run.failure_record_queued:
                return
            try:
                record = self._finish_job(run.job.id)
            except Exception as exc:
                logger.error("Video job failure could not be saved: %s", type(exc).__name__)
                return
            run.failure_record_queued = True
        if wait:
            self._check_failure_record(record)
        else:
            record.add_done_callback(self._check_failure_record)

    @staticmethod
    def _check_failure_record(record: Future[None]) -> None:
        try:
            record.result()
        except Exception as exc:
            logger.error("Video job failure could not be saved: %s", type(exc).__name__)
