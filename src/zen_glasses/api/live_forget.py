"""Coordinate saved and live memory deletion."""

import asyncio
import logging
from collections.abc import Callable
from dataclasses import dataclass

from zen_glasses.api.live_memory import LiveMemory
from zen_glasses.api.live_reminders import LiveReminders
from zen_glasses.api.live_video import VIDEO_STOP_SECONDS
from zen_glasses.enrolment.items import ItemEnrolments
from zen_glasses.memory.store import ForgetResult
from zen_glasses.perception.pipeline import PerceptionPipeline
from zen_glasses.video.jobs import VideoJobs

logger = logging.getLogger(__name__)


class VideoStopFailed(Exception):
    """Forget could not stop video before making changes."""


@dataclass(frozen=True)
class ForgetReport:
    type: str | None
    counts: dict[str, int]
    files: dict[str, int]
    file_cleanup_failed: bool = False


class LiveForget:
    def __init__(
        self,
        memory: LiveMemory,
        reminders: LiveReminders,
        pipeline: PerceptionPipeline | None = None,
        teaching: ItemEnrolments | None = None,
    ):
        self.memory = memory
        self.reminders = reminders
        self.pipeline = pipeline
        self.teaching = teaching
        self.version = 0
        self.busy = False
        self.clear_audience: Callable[[], None] = lambda: None
        self._lock = asyncio.Lock()
        self._pending = 0
        self._paused_video: VideoJobs | None = None

    @property
    def is_open(self) -> bool:
        return self.reminders.is_open

    def is_old(self, version: int) -> bool:
        return self.busy or version != self.version

    async def forget(self, entity_id: int | None, video: VideoJobs | None = None) -> ForgetReport | None:
        def start():
            self._pending += 1
            return self._forget(entity_id, video)

        return await self.reminders.run_change(start)

    async def _entity_exists(self, entity_id: int | None) -> bool:
        return (
            entity_id is None or await asyncio.to_thread(self.memory.store.get_entity, entity_id) is not None
        )

    async def _forget(self, entity_id: int | None, video: VideoJobs | None) -> ForgetReport | None:
        try:
            async with self._lock:
                if video is not None:
                    if not await self._entity_exists(entity_id):
                        return None
                    await self._stop_video(video)
                    self._paused_video = video
                return await self._forget_memory(entity_id, check_exists=video is not None)
        finally:
            # A second forget can already be waiting for the lock when the first one finishes.
            self._pending -= 1
            if self._pending == 0 and self._paused_video is not None:
                self._paused_video.resume_uploads()
                self._paused_video = None

    @staticmethod
    async def _stop_video(video: VideoJobs) -> None:
        try:
            if await asyncio.to_thread(video.stop, VIDEO_STOP_SECONDS):
                return
        except Exception as exc:
            logger.error("Video stop for forget failed: %s", type(exc).__name__)
        video.block_uploads_after_failed_stop()
        raise VideoStopFailed

    async def _forget_memory(self, entity_id: int | None, *, check_exists: bool) -> ForgetReport | None:
        async with self.reminders._change_lock:
            if check_exists and not await self._entity_exists(entity_id):
                return None
            self.busy = True
            try:
                if self.teaching is not None:
                    self.teaching.resetting = entity_id is None
                    self.teaching.forget(entity_id)
                result = await asyncio.wrap_future(self.memory.submit(lambda: self._save(entity_id)))
                if result is None:
                    return None
                self.version += 1
                self.reminders.forget(entity_id, result.reminder_ids)
                if self.teaching is not None:
                    self.teaching.forget(entity_id)
                self.clear_audience()
            finally:
                if self.teaching is not None:
                    self.teaching.resetting = False
                self.busy = False

        file_cleanup_failed = False
        try:
            files = await asyncio.wrap_future(
                self.memory.submit(lambda: self.memory.store._clean_up_files(result.paths))
            )
        except Exception as exc:
            logger.error("Forget file clean-up failed: %s", type(exc).__name__)
            # The database is already saved, and the file job could not verify its counts.
            file_cleanup_failed = True
            files = {"deleted": 0, "missing": 0, "left": len(result.paths)}
        if self.pipeline is not None:
            try:
                await asyncio.to_thread(self.pipeline.refresh_prompts)
            except Exception as exc:
                logger.error("Forget detector refresh failed: %s", type(exc).__name__)
        return ForgetReport(result.type, result.counts, files, file_cleanup_failed=file_cleanup_failed)

    def _save(self, entity_id: int | None) -> ForgetResult | None:
        result = self.memory.store.forget(entity_id)
        if result is not None:
            self.memory.clear_deleted_session(result.session_ids)
            if self.pipeline is not None:
                self.pipeline.forget(entity_id)
        return result
